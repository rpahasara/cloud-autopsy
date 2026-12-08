# Product requirements

**Status: PROPOSED. Every requirement below is Draft**, using the same rule as the [SRS](../srs.md): only the named requirement authority may mark a requirement Approved, and that authority (CA-ROLE-006) is still unassigned.

These are **product-level** requirements for the platform. They do not replace or renumber the 36 engine requirements CA-FR-001 to 014, CA-NFR-001 to 010 and CA-SEC-001 to 012, which remain authoritative for the investigation engine. The "Trace" column names the engine requirements each product requirement extends.

The "Features" column omits the `CA-FEAT-` prefix: `INV-001` means `CA-FEAT-INV-001`.

**Priority:** Must, Should or Could, within the named release. **Verification:** Test, Inspection, Analysis or Demonstration, as in the SRS.

## Principles (apply to every release)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-PRN-001 | Every product assertion (cause, finding, recommendation, report statement) shall cite evidence IDs that exist in the tenant's evidence store and are bound to the producing run | Must | All | CA-FR-004, CA-FR-008, CA-NFR-002 | INV-001, RPT-001 | Test |
| CA-PRQ-PRN-002 | No AI model output shall set or change the status of a hypothesis, finding, approval or outcome | Must | All | CA-FR-007, CA-SEC-002, CA-SEC-004, CA-SEC-012 | AI-002 | Test |
| CA-PRQ-PRN-003 | Read-plane components shall hold no infrastructure write credentials | Must | All | CA-FR-014, CA-SEC-001 | ING-002, REM-005 | Test, Inspection |
| CA-PRQ-PRN-004 | Missing, conflicting or out-of-order evidence shall produce an explicit gap, unknown or abstention, never a silent omission or a positive conclusion | Must | All | CA-FR-005, CA-FR-009 | INV-008, ING-019 | Test |
| CA-PRQ-PRN-005 | Every result shall pin the contract, rule, catalog, policy, template, model and prompt versions that produced it, and replay with the same pins shall reproduce it | Must | All | CA-FR-010, CA-NFR-001 | FND-007, RPT-001 | Test |
| CA-PRQ-PRN-006 | Product text shall state capabilities and coverage only as recorded in the coverage matrix and feature catalog | Must | All | CA-SEC-012 | FND-001 | Inspection |
| CA-PRQ-PRN-007 | Existing contract profiles 1 to 5, rule profiles 1 to 4 and migrations 0001 to 0010 shall remain byte-identical and replayable | Must | All | CA-NFR-001, CA-NFR-010 | FND-007 | Test |

## Acquisition (ACQ)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-ACQ-001 | Each adapter shall declare an exhaustive allowlist of provider operations, and the platform shall reject observations outside its declared types and scope | Must | CA-REL-1 | CA-FR-001, CA-SEC-009 | ING-001 | Test |
| CA-PRQ-ACQ-002 | Acquisition credentials shall be short-lived, scoped to the job, and issued only by the credential broker; no long-lived customer secret shall be stored in the core database | Must | CA-REL-1 | CA-SEC-005 | ING-002 | Test, Inspection |
| CA-PRQ-ACQ-003 | Adapters shall never call operations that return secret values | Must | CA-REL-1 | CA-SEC-001, CA-SEC-005 | ING-007, ING-009, ING-011 | Test |
| CA-PRQ-ACQ-004 | Throttling, permission denial and API failure shall produce typed gaps for exactly the affected scope; resources in that scope shall become stale, never deleted | Must | CA-REL-1 | CA-FR-005, CA-NFR-009 | ING-019 | Test |
| CA-PRQ-ACQ-005 | Every adapter shall publish a least-privilege permission template, and automated tests shall prove that its identity is denied writes and secret reads | Must | CA-REL-1 | CA-SEC-001 | PSEC-002 | Test |
| CA-PRQ-ACQ-006 | Agents and edge collectors shall connect outbound only, with enrolled mTLS identities and signed binaries | Must | CA-REL-1 | CA-SEC-001, CA-SEC-011 | ING-006, ING-015 | Test, Inspection |
| CA-PRQ-ACQ-007 | Discovery shall support scheduled full scans and event-driven updates, with per-tenant fair scheduling and metered-API budgets | Should | CA-REL-1 | CA-NFR-009 | ING-019 | Test |
| CA-PRQ-ACQ-008 | Kubernetes, AWS and Azure MVP categories shall be discoverable at levels L1 to L3 | Must | CA-REL-1 | — | ING-005, ING-007, ING-009 | Demonstration, Test |
| CA-PRQ-ACQ-009 | GCP shall be discoverable at levels L1 to L3 | Must | CA-REL-3 | — | ING-011 | Demonstration, Test |

## Resource model (URM)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-URM-001 | Every resource shall have a canonical identifier that is stable across scans and unique within a tenant, assigned from the registry binding and never from payload claims | Must | CA-REL-0 | CA-FR-002 | URM-001 | Test |
| CA-PRQ-URM-002 | Re-creation of a resource under the same name shall be distinguishable from continuity where provider evidence allows, and recorded as ambiguous where it does not | Must | CA-REL-1 | CA-FR-002 | URM-003 | Test |
| CA-PRQ-URM-003 | The platform shall reconstruct inventory and relationships as of any past time within retention, reporting uncertain boundaries | Must | CA-REL-1 | CA-FR-003 | URM-005 | Test |
| CA-PRQ-URM-004 | Relationships shall record their basis (declared, observed, inferred); inferred relationships shall never support a causal conclusion | Must | CA-REL-1 | CA-FR-004 | URM-004, INV-006 | Test |
| CA-PRQ-URM-005 | Provider-native properties shall be preserved after minimization, with their native schema version | Must | CA-REL-1 | CA-NFR-004 | URM-002 | Inspection, Test |
| CA-PRQ-URM-006 | Graph queries shall be bounded and shall mark truncated results | Must | CA-REL-1 | CA-NFR-009 | URM-004 | Test |

## Investigation (INV)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-INV-001 | The engine shall support change-induced incident mechanisms across Kubernetes, AWS and Azure, each with declared prerequisites and evidence kinds | Must | CA-REL-1 | CA-FR-004, CA-FR-006 | INV-001, INV-002 | Test |
| CA-PRQ-INV-002 | Joins across scopes shall use only cited relationship edges with a declared or observed basis | Must | CA-REL-1 | CA-FR-004 | INV-006 | Test |
| CA-PRQ-INV-003 | Alerts from supported alerting systems shall open incidents with a proposed scope and window | Should | CA-REL-1 | CA-FR-001 | INV-004, INV-005 | Test |
| CA-PRQ-INV-004 | Each abstention shall state what additional evidence would resolve it, where determinable | Should | CA-REL-1 | CA-FR-009 | INV-008 | Test |
| CA-PRQ-INV-005 | A confidence score shall be displayed only when calibrated on an evaluated corpus, and never on an abstention | Must | CA-REL-6 | CA-FR-009, CA-NFR-007 | INV-009 | Analysis |

## AI (AI)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-AI-001 | All model traffic shall pass through the model gateway, which enforces route allowlists, redaction, budgets and logging | Must | CA-REL-3 | CA-SEC-006, CA-SEC-010 | AI-001 | Test |
| CA-PRQ-AI-002 | Models shall have no database, provider or network access beyond their approved route, and no side-effecting tools | Must | CA-REL-3 | CA-SEC-002 | AI-001 | Test |
| CA-PRQ-AI-003 | Every displayed AI-assisted sentence shall pass citation and fact validation against the run's evidence; failing text shall be dropped and counted | Must | CA-REL-3 | CA-FR-008, CA-SEC-004 | AI-002, AI-005 | Test |
| CA-PRQ-AI-004 | No external model route shall be enabled without a CA-DEC-004 data-egress approval and tenant opt-in | Must | CA-REL-3 | CA-SEC-006 | AI-007 | Inspection, Test |
| CA-PRQ-AI-005 | Adversarial corpora shall show zero injection success and zero displayed unsupported claims before any model or prompt release | Must | CA-REL-3 | CA-SEC-003 | AI-008 | Test |

## Security posture, compliance and FinOps (SPM, GOV, FIN)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-SPM-001 | Posture rules shall be deterministic and versioned, cite evidence, and return "not evaluated" when required fields are unavailable | Must | CA-REL-3 | CA-NFR-002 | SPM-001, SPM-002 | Test |
| CA-PRQ-SPM-002 | Exceptions shall have an owner, reason, scope and expiry, and be audited | Must | CA-REL-3 | CA-SEC-008 | SPM-005 | Test |
| CA-PRQ-GOV-001 | Compliance assessments shall be sealed, reproducible and exportable for auditors, and shall make no attestation claim | Must | CA-REL-5 | CA-SEC-012 | GOV-002 | Test, Inspection |
| CA-PRQ-FIN-001 | Normalized cost totals shall reconcile with provider billing exports for the same period and scope | Must | CA-REL-3 | — | FIN-001 | Test |
| CA-PRQ-FIN-002 | Estimated and realized savings shall be distinguished, each with its basis | Must | CA-REL-3 | CA-SEC-012 | FIN-003, FIN-004 | Inspection |
| CA-PRQ-FIN-003 | Unattributable cost shall be shown as unallocated with reasons | Must | CA-REL-3 | CA-FR-005 | FIN-002 | Test |

## Reporting (RPT)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-RPT-001 | Reports shall be built only from verified results through a canonical, versioned report document | Must | CA-REL-1 | CA-FR-012, CA-FR-010 | RPT-001 | Test |
| CA-PRQ-RPT-002 | Abstentions, gaps and not-evaluated results shall appear in every report that covers them, and templates shall not be able to remove them | Must | CA-REL-1 | CA-FR-009 | RPT-001, RPT-011 | Test |
| CA-PRQ-RPT-003 | Exports shall be inert: no script or remote assets in HTML, formula injection neutralized in CSV and XLSX | Must | CA-REL-1 | CA-SEC-003, CA-SEC-009 | RPT-002, RPT-004 | Test |
| CA-PRQ-RPT-004 | Report digests shall be signed, and exported reports shall be verifiable offline | Should | CA-REL-1 | CA-SEC-007 | RPT-012 | Test |
| CA-PRQ-RPT-005 | The platform shall export incident RCA reports in HTML, PDF, Markdown and JSON | Must | CA-REL-1 | CA-FR-012 | RPT-002, RPT-003, RPT-005 | Demonstration |
| CA-PRQ-RPT-006 | Scheduled reports shall enforce access control at read time and deliver only to administrator-approved destinations | Must | CA-REL-4 | CA-SEC-005 | RPT-010 | Test |

## Remediation (REM)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-REM-001 | Remediation plans shall consist only of typed actions from the action catalog, with resolved parameters, preconditions, rollback and blast radius | Must | CA-REL-4 | CA-FR-014 | REM-001, REM-002 | Test |
| CA-PRQ-REM-002 | An approval shall bind to the plan digest, targets, preconditions and expiry; any plan change shall invalidate it | Must | CA-REL-7 | CA-SEC-012 | REM-004 | Test |
| CA-PRQ-REM-003 | Plan authors shall not approve their own plans; high-risk plans shall require two approvers | Must | CA-REL-7 | CA-SEC-012 | REM-004 | Test |
| CA-PRQ-REM-004 | Execution credentials shall be minted per execution, scoped to the plan's targets and actions, and expire with the execution window | Must | CA-REL-7 | CA-SEC-001, CA-SEC-005 | REM-005 | Test |
| CA-PRQ-REM-005 | Preconditions shall be re-verified by fresh read-only acquisition before each step; a mismatch shall halt execution | Must | CA-REL-7 | CA-FR-014 | REM-005 | Test |
| CA-PRQ-REM-006 | An emergency stop shall halt all executions and revoke issued write credentials | Must | CA-REL-7 | CA-SEC-010 | REM-007 | Test, Demonstration |
| CA-PRQ-REM-007 | Policy pre-authorization shall be limited to reversible, low-risk action types and shall exclude IAM, security-control and data-deletion actions | Must | CA-REL-7 | CA-SEC-012 | REM-008 | Inspection, Test |

## Enterprise and operations (ENT)

| ID | Requirement | Priority | Release | Trace | Features | Verification |
|---|---|---|---|---|---|---|
| CA-PRQ-ENT-001 | Every data-plane row shall carry a tenant identifier, and row-level security shall enforce tenant isolation for every runtime role | Must | CA-REL-3 | CA-SEC-007 | FND-009, ENT-005 | Test |
| CA-PRQ-ENT-002 | Users shall authenticate through OIDC (CA-REL-3) and SAML (CA-REL-5); administrators and approvers shall use MFA | Must | CA-REL-3 | CA-SEC-008 | ENT-003, ENT-007 | Test |
| CA-PRQ-ENT-003 | Security-relevant actions shall be recorded in an append-only, tenant-scoped, hash-chained audit log | Must | CA-REL-2 | CA-SEC-008 | FND-013 | Test |
| CA-PRQ-ENT-004 | Tenant data shall be pinned to its region, including AI routes, unless the tenant opts in otherwise | Must | CA-REL-4 | CA-SEC-006 | ENT-009 | Test |
| CA-PRQ-ENT-005 | Tenant deletion shall remove all tenant data within a stated deadline and produce a signed deletion record | Must | CA-REL-4 | CA-SEC-007 | FND-012 | Test |
| CA-PRQ-ENT-006 | The same versioned artifacts shall run in single-node, hybrid SaaS and enterprise self-hosted modes | Should | CA-REL-5 | CA-NFR-005 | ENT-011, ENT-012 | Demonstration |
| CA-PRQ-ENT-007 | Availability, latency, freshness and recovery objectives shall be set from measurement and verified before CA-REL-4 | Must | CA-REL-4 | CA-NFR-008 | ENT-015 | Analysis, Test |
| CA-PRQ-ENT-008 | Every shipped artifact shall have an SBOM, build provenance and a signature | Must | CA-REL-2 | CA-SEC-011 | FND-006, COM-004 | Inspection |

## Traceability notes

- Every `CA-PRQ` requirement traces to at least one feature, and every feature traces to a milestone ([FEATURE-CATALOG](FEATURE-CATALOG.md)). The consistency check run for this package is in [README](README.md#traceability-results).
- Requirements with an empty engine trace ("—") are new platform scope with no Phase 1 counterpart. They are the scope the charter amendment (CA-PAD-001) would introduce.
