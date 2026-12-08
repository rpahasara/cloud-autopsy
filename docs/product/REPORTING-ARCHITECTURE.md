# Reporting architecture

**Status: PROPOSED** (decision [CA-PAD-012](DECISION-REGISTER.md)). **No reporting or export exists today.** The API serves JSON results, and the dashboard's Reports view is disabled ("not available in this version"). SRS requirement CA-FR-012 (inspect and export) and the Phase 1C proposal of "json or inert text" exports remain the engine-level requirements this subsystem satisfies.

## 1. Principles

1. **Reports are derived, never authored.** A report is built from verified results, findings and evidence. It is not hand-edited text, and every factual statement links to evidence IDs.
2. **One canonical document, many renders.** Each report is first a canonical, versioned JSON document. All formats render from it deterministically.
3. **Reproducible.** A report records:
   - the template version;
   - the result and finding digests it used;
   - the rule, catalog and policy versions behind them;
   - the AI route and prompt versions, if any text is AI-assisted.

   Re-rendering the same document with the same template gives byte-identical output for text formats. PDF is identical up to the documented renderer metadata.
4. **Honest.** Abstentions, gaps, uncertainty and "not evaluated" results appear in reports at the same prominence as conclusions. A report never says more than its results.
5. **Inert and safe.** Exported HTML has no script and no remote assets. All telemetry-derived text is escaped. Spreadsheet exports neutralize formula injection.

## 2. Pipeline

```mermaid
flowchart LR
  REQ[Report request: type, scope, period, audience, template] --> AUTHZ[Authorization and redaction policy]
  AUTHZ --> COL[Collect verified inputs: results, findings, forecasts, cost facts]
  COL --> DOC[Canonical report document, ca-report document version, digest]
  DOC --> SIGN[Sign digest]
  DOC --> R1[HTML] --> PDF[PDF, isolated headless renderer]
  DOC --> R2[Markdown]
  DOC --> R3[JSON]
  DOC --> R4[CSV]
  DOC --> R5[XLSX]
  PDF & R1 & R2 & R3 & R4 & R5 --> STORE[Content-addressed artifact store]
  STORE --> DIST[Distribution: download, scheduled email, webhook, object storage, ticket attachment]
```

### 2.1 Canonical report document

| Section | Content |
|---|---|
| `header` | Report type, ID, version, tenant, scope, period, generation time, template version, classification label |
| `provenance` | Digests of every input result and finding, with their rule, catalog and policy versions; coverage summary |
| `sections[]` | Typed blocks: `summary`, `timeline`, `hypotheses`, `findings_table`, `chart_data`, `graph_excerpt`, `recommendations`, `gaps_and_uncertainty`, `appendix_evidence` |
| `statements[]` | Each factual statement: text template ID, parameters, cited evidence IDs, origin (`deterministic`, `ai_validated`) |
| `redactions` | What was redacted and by which policy (without revealing the content) |
| `integrity` | Document digest and signature reference |

AI-assisted text appears only as `ai_validated` statements that passed citation validation ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md) §4). The report shows the label.

## 3. Report catalog

| Report | Audience | Core sections | First release |
|---|---|---|---|
| Incident RCA | Engineers, incident commander | Summary, impact, timeline with uncertainty, hypotheses and their prerequisites, root cause or abstention with reasons, evidence appendix, gaps, recommendations | CA-REL-1 |
| Executive summary | Leadership | Plain-language outcome, impact, cause (or "undetermined"), actions, risk | CA-REL-2 |
| Change-impact | Engineers, change managers | Changes in a period, affected resources via graph, related incidents | CA-REL-3 |
| Infrastructure health | Operations | Inventory, coverage, stale or unknown resources, incidents, availability signals | CA-REL-3 |
| Security and posture | Security | Findings by severity, trends, exceptions, evidence | CA-REL-4 |
| FinOps and cost savings | FinOps, finance | Cost by scope, anomalies, waste, estimated versus realized savings | CA-REL-4 |
| Remediation and recovery | Engineers, auditors | Plan, approvals, execution steps, verification results, rollback | CA-REL-4 (plans), CA-REL-7 (executions) |
| Compliance assessment | GRC, auditors | Control results with evidence, exceptions, not-evaluated controls, framework mapping version | CA-REL-5 |
| Predictive risk | Operations, leadership | Forecasts with intervals and horizons, model versions, backtest references | CA-REL-6 |

## 4. Formats

| Format | Use | Notes |
|---|---|---|
| HTML | Primary interactive and print layout | Self-contained, inline CSS, no script, no remote assets |
| PDF | Distribution and archiving | Rendered from HTML by a digest-pinned headless Chromium in the `render` sandbox (no network, no credentials); PDF/A for archival is evaluated in CA-MS-10 |
| Markdown | Tickets, wikis, chat | Generated from the canonical document |
| JSON | Machine use | The canonical document itself, with schema version |
| CSV | Tabular sections | One file per table; formula injection neutralized |
| XLSX | Spreadsheet users | Generated with a vetted library in the `render` tier (CA-PAD-003); formula injection neutralized |

## 5. Scheduling and distribution

- Report schedules are records: type, scope, cadence, recipients, format and template. They run as jobs in the scheduler (CA-PAD-006).
- Distribution channels: email, webhook, object-storage drop, ticket attachment, chat notifications with links. Delivery is to authorized recipients only. External delivery needs the tenant administrator's approval of the destination.
- Links rather than attachments by default, so access control applies at read time and revocation works.

## 6. Branding and customization

Templates are versioned artifacts with:
- tenant branding (logo, colours, fonts from an approved set);
- section toggles;
- language.

Custom templates are restricted to layout and text. A custom template cannot change what a statement says or remove gaps and abstentions, because those blocks are mandatory.

## 7. Access control, redaction and integrity

- **Access control.** Report generation and reading follow RBAC scopes. A report includes only resources the requester may see.
- **Redaction policies** per audience: for example, the executive summary excludes resource identifiers, and the external auditor view excludes internal names. Redaction is applied to the canonical document before rendering and recorded in `redactions`.
- **Integrity.** The canonical document digest is signed with a platform key held in a KMS. Exported artifacts embed the digest and a verification reference. Anyone with the public key can verify an exported report.
- **Versioning.** Regenerating a report creates a new version. Old versions are immutable, and retained per the report retention class.

## 8. Relationship to existing components

- **Inputs.** The verify-on-read result store (006a), result digests and citations (`engine/result.py`) are the report inputs. No report reads unverified data.
- **The dashboard.** The disabled Reports view becomes the entry point in CA-MS-10.
