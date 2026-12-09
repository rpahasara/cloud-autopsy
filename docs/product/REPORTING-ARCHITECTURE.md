# Reporting architecture

**Status: PROPOSED** (decision [CA-PAD-012](DECISION-REGISTER.md)). **No reporting or export exists today.** The API serves JSON results, and the dashboard's Reports view is disabled ("not available in this version"). SRS requirement CA-FR-012 (inspect and export) and the Phase 1C proposal of "json or inert text" exports remain the engine-level requirements this subsystem satisfies. Product requirements are CA-PRQ-RPT-001 to 010 in [PRODUCT-REQUIREMENTS](PRODUCT-REQUIREMENTS.md).

## 1. Principles

1. **Reports are derived, never authored.** A report is built from verified results, findings and evidence. It is not hand-edited text, and every factual statement links to evidence IDs or states explicitly that evidence is missing.
2. **One canonical document, many renders.** Each report is first a canonical, versioned JSON document. All formats render from it deterministically. Renders never add facts.
3. **Reproducible.** A report pins every version that shaped it (§4). Re-rendering the same document with the same template and renderer gives byte-identical output for text formats. PDF is identical up to the renderer metadata listed in §6.
4. **Honest.** Abstentions, gaps, uncertainty and "not evaluated" results appear at the same prominence as conclusions. A report never says more than its results.
5. **Inert and isolated.** Exported HTML has no script and no remote assets. All telemetry-derived text is escaped. Spreadsheet exports neutralize formula injection. Rendering happens in a sandbox with no network and no credentials.
6. **Verifiable without the platform.** Anyone with the published verification key can check, offline, that a document and its exported files are authentic and unchanged.

## 2. Pipeline

```mermaid
flowchart TB
  REQ["Report request: type, scope, period, audience"] --> AUTHZ["Authorization: caller scope"]
  AUTHZ --> COL["Collect verified inputs"]
  COL --> DOC["Canonical document, signed"]
  DOC --> RED["Redaction policy for the audience"]
  RED --> ADOC["Audience document, signed"]
  ADOC --> RENDER["Render sandbox: no network, no credentials"]
  RENDER --> FILES["HTML, PDF, Markdown, JSON"]
  FILES --> MAN["Export manifest: file hashes and versions, signed"]
  MAN --> STORE["Content-addressed artifact store"]
  STORE --> DIST["Download, or approved delivery"]
```

For the engineering audience the audience document is the canonical document itself, with no redaction. CSV and XLSX are added in CA-REL-5. Signing keys are held in a KMS ([CA-FEAT-PSEC-007](FEATURE-CATALOG.md)). The signing service signs digests only and never sees the render sandbox.

## 3. Canonical report document

| Section | Content |
|---|---|
| `header` | Report type, report ID, report version, tenant, scope, period, generation time, audience, classification label |
| `provenance` | Digests of every input result and finding, with their contract, rule, catalog and policy versions; coverage summary for the scope and period |
| `sections[]` | Typed blocks: `summary`, `timeline`, `hypotheses`, `findings_table`, `health_table`, `chart_data`, `graph_excerpt`, `recommendations`, `gaps_and_uncertainty`, `appendix_evidence` |
| `statements[]` | Each factual statement: text template ID, parameters, cited evidence IDs, origin (`deterministic`, `ai_validated`) |
| `gaps[]` | Every coverage gap, abstention and not-evaluated result in scope, each with its typed reason. Mandatory; may be empty only when there are none |
| `evidence_refs[]` | Every cited evidence ID with its kind, source, observation interval and digest; content is not embedded unless the audience policy allows it |
| `redaction` | For an audience document: the source document digest, the redaction policy ID and version, and the classes of content removed (never the content) |
| `versions` | Document schema, template, renderer, redaction policy, and the AI route and prompt versions if any text is AI-assisted |

AI-assisted text appears only as `ai_validated` statements that passed citation validation ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md) §4), and carries a visible label. There is no AI text in CA-REL-1 to 4.

## 4. Integrity: signatures, hashes, manifests and version binding

There are three signed objects, each with one purpose:

| Object | What is signed | Proves |
|---|---|---|
| **Canonical document signature** | The digest of the canonical JSON bytes of the full document | The content and its provenance are as generated |
| **Audience document signature** | The digest of each redacted audience document, which names the full document's digest and the redaction policy | This redacted version derives from that document under that policy |
| **Export manifest signature** | The manifest (`ca-report-export-manifest/<version>`) | Exactly these files were produced from this document by these versions |

**Export manifest contents:**
- report ID, report version and audience;
- the signed document digest it renders;
- for each exported file: file name, format, media type, byte length and SHA-256 hash;
- the template ID and version, renderer ID and version (for PDF, the pinned headless browser image digest), and redaction policy version;
- generation time and signing key ID.

**Version binding.** A render is valid only for the exact template and renderer versions in its manifest. Changing either produces a new manifest, even when the document is unchanged. Old manifests remain verifiable.

**Offline verification.** A small, dependency-free verifier ([CA-FEAT-RPT-012](FEATURE-CATALOG.md), [RPT-013](FEATURE-CATALOG.md)) takes a manifest, its files and the published public key. It checks:
1. the manifest signature;
2. each file's hash against the manifest;
3. the document signature and, for an audience document, its link to the source document digest.

It needs no network and no platform access. A verified report proves origin and integrity, not that its conclusions are correct.

**Key management.** Keys are rotated on a schedule; old public keys stay published for verification. A compromised key is revoked and listed; the verifier reports "signed with a revoked key" rather than "valid".

## 5. Audience-specific redacted versions

- A redacted version is a **separate canonical document**, derived from the full document by a versioned redaction policy, and signed in its own right. It is never produced by editing a rendered file.
- Built-in policies (initial set, Proposed): `engineering` (full), `executive` (no resource identifiers or evidence content), `external-auditor` (no internal names; evidence referenced by digest), `customer-shareable` (no AU4 Labs internal data, for dedicated deployments).
- Redaction may remove **content**, never **gaps or abstentions**: if a gap's description is removed, the gap entry remains with its reason class.
- The `redaction` section records which classes were removed, so readers know the version is redacted.

## 6. Formats and rendering

| Format | Use | Notes | Release |
|---|---|---|---|
| HTML | Interactive and print layout | Self-contained; inline CSS; no script; no remote assets | CA-REL-1 |
| PDF | Distribution and archiving | Rendered from the HTML by a digest-pinned headless Chromium in the `render` sandbox; PDF/A for archiving evaluated in CA-MS-10 | CA-REL-1 |
| Markdown | Tickets, wikis, chat | Generated from the document | CA-REL-1 |
| JSON | Machine use | The audience document itself | CA-REL-1 |
| CSV | Tabular sections | One file per table; formula injection neutralized | CA-REL-5 |
| XLSX | Spreadsheet users | Vetted library in the `render` tier (CA-PAD-003); formula injection neutralized | CA-REL-5 |

**PDF without network access.** The render sandbox has no network interface other than loopback, no DNS, and no credentials. The headless browser is started with networking disabled, and loads the HTML from a local file. Fonts and images are embedded in the HTML. A render that tries any network access fails, and CI includes a test that proves it (CA-PRQ-RPT-007). Variable PDF metadata (creation time, producer ID) is fixed or recorded in the manifest, so the hash is reproducible for the same inputs.

**On-demand RCA PDF in the MVP.** Incident RCA reports in HTML, PDF, Markdown and JSON are generated on demand in CA-REL-1 (CA-MS-10).

## 7. Report catalog

| Report | Audience | Core sections | First release |
|---|---|---|---|
| Incident RCA | Engineers, incident commander | Summary, impact, timeline with uncertainty, hypotheses and prerequisites, root cause or abstention with reasons, deterministic recommendations, evidence appendix, gaps | CA-REL-1 |
| Change-impact | Engineers, change managers | Changes in a period, affected resources via graph, related alerts and incidents | CA-REL-1 |
| Infrastructure health | Operations | Health by scope, freshness, coverage, stale or unknown resources, open alerts and incidents | CA-REL-1 |
| Executive summary | Leadership | Plain-language outcome, impact, cause (or "undetermined"), actions, risk | CA-REL-2 |
| Security and posture | Security | Findings by severity, trends, exceptions, evidence | CA-REL-5 |
| FinOps and cost savings | FinOps, finance | Cost by scope, anomalies, waste, estimated versus realized savings | CA-REL-5 |
| Remediation plan | Engineers, change managers | Plan, preview, blast radius, rollback notes | CA-REL-5 (export-only plans) |
| Remediation execution | Engineers, auditors | Approvals, steps, verification results, rollback | CA-REL-8 |
| Compliance assessment | GRC, auditors | Control results with evidence, exceptions, not-evaluated controls, framework mapping version | CA-REL-6 |
| Predictive risk | Operations, leadership | Forecasts with intervals and horizons, model versions, backtest references | CA-REL-7 |

## 8. Retention, revocation of access and deletion

| Concern | Design | Release |
|---|---|---|
| **Retention** | Each report version has a retention class (for example `incident`, `compliance`, `routine`), with a default, tenant-configurable bounds and a legal-hold flag. It extends the Proposed evidence lifecycle in [CA-DEC-005](../architecture/adr/CA-DEC-005.md); periods are undecided (CA-PRQ-RPT-009) | CA-REL-2 |
| **Revocation of access** | Platform-held copies are served through authorized links checked at read time. Revoking a user, a share link or a report version stops further downloads immediately. Links, not attachments, are the default | CA-REL-2 |
| **Deletion** | Deleting a report version removes its documents, files and manifests from the artifact store within the stated deadline, leaving a signed tombstone (report ID, version, digests, deletion time, reason). Verification of a deleted report's files still works offline, because it needs only the files and the public key | CA-REL-2 |
| **Copies outside the platform** | Files already downloaded or delivered cannot be recalled. The product says so where reports are shared, and the tombstone records that delivered copies may exist | CA-REL-2 |
| **Evidence expiry** | When evidence cited by a report expires, the report stays readable; its evidence appendix shows "expired" for that evidence, never "missing" or "corrupt" (CA-TEST-SEC-007) | CA-REL-2 |
| **Tenant deletion** | Removes all reports with the tenant's data (CA-PRQ-ENT-005) | CA-REL-4 |

## 9. Scheduling, branding and external delivery (later)

These are optional capabilities in CA-REL-5 (CA-MS-20), not part of the MVP:
- **Scheduling.** Schedules are records (type, scope, cadence, recipients, format, template) run by the scheduler (CA-PAD-006).
- **External delivery.** Email, webhook, object-storage drop, ticket attachment, chat links. Each destination is approved by a tenant administrator and recorded as a PTB-9 crossing. Access control applies at read time.
- **Branding.** Templates may change layout, logo, colours, fonts from an approved set, section order and language. They cannot change statements, remove gaps or abstentions, or remove the redaction and integrity notices, because those blocks are mandatory.

## 10. Relationship to existing components

- **Inputs.** The verify-on-read result store (006a), result digests and citations (`engine/result.py`) are the report inputs. No report reads unverified data.
- **Dashboard.** The disabled Reports view becomes the entry point in CA-MS-10.
- **Requirements.** CA-PRQ-RPT-001 to 010 and the features CA-FEAT-RPT-001 to 015 trace through [TRACEABILITY](TRACEABILITY.md).
