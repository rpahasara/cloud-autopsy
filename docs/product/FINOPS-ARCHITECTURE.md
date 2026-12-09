# FinOps architecture

**Status: PROPOSED. Nothing is implemented.** FinOps is an optional commercial capability (CA-REL-5, CA-MS-16) and is not required for the minimum commercial release ([MASTER-ROADMAP](MASTER-ROADMAP.md)). Cost data is customer financial data. It is handled under the same minimization, tenancy and residency rules as all evidence ([ENTERPRISE-ARCHITECTURE](ENTERPRISE-ARCHITECTURE.md)).

## 1. Objectives

1. Attribute cost to resources, services, teams and environments, using cited cost evidence.
2. Detect waste and optimization opportunities with explainable, evidence-backed findings.
3. Connect cost to change: "what change increased cost", using the same change history and ordering rules as RCA.
4. Report savings honestly: **estimated** savings are labelled as estimates, with their basis. **Realized** savings are claimed only from observed billing after a change.

## 2. Data sources

| Provider | Primary source | Supplementary |
|---|---|---|
| AWS | Cost and Usage Report / Data Exports (FOCUS format where available) in the customer's S3 bucket | Cost Explorer API (metered; budgeted); Savings Plans and Reserved Instance inventory; Compute Optimizer recommendations as evidence |
| Azure | Cost Management exports (FOCUS where available) to the customer's storage | Reservations and savings plans; Azure Advisor cost recommendations as evidence |
| GCP | Cloud Billing export to BigQuery | Committed use discounts; Recommender API as evidence |
| Oracle Cloud | Cost and usage reports | — |
| Kubernetes | Allocation from resource requests and usage (metrics via CA-PAD-017) against node cost | OpenCost-compatible allocation model as a reference, subject to licence review |
| Private cloud and on-premises | Customer-supplied rate cards (amortized hardware, power, licences) | — |

The **FinOps Open Cost and Usage Specification (FOCUS)** is the normalized schema target. Provider-native columns are kept alongside, following the [native-semantics rule](UNIVERSAL-RESOURCE-MODEL.md).

## 3. Data model

```mermaid
flowchart TB
  EXP["Billing exports: cost_line observations"] --> NORM["FOCUS-normalized cost records"]
  NORM --> ATTR["Attribution: resource IDs, tags,<br/>accounts, allocation rules"]
  ATTR --> AGG["Cost facts by day, resource,<br/>service, team, environment"]
  AGG --> WASTE["Waste and optimization evaluators"]
  AGG --> ANOM["Cost anomaly signals"]
  CHG["Change records from the resource model"] --> CAUSE["Cost change attribution"]
  AGG --> CAUSE
  WASTE --> FIND["Findings and recommendations with evidence"]
  ANOM --> FIND
  CAUSE --> FIND
```

- **Cost lines** are observations, with provenance: export file, row digest and billing period. Late corrections from providers arrive as new observations, never as edits.
- **Attribution rules** are versioned:
  - resource ID match;
  - tag and label policies;
  - shared-cost allocation (proportional, even, or fixed);
  - Kubernetes allocation.

  An unattributable cost is shown as "unallocated" with the reason. It is never silently spread.
- **Cost facts** are derived, recomputable aggregates, kept with their rule versions.

## 4. Optimization and waste detection

Each detector is a deterministic, versioned rule with cited evidence and an estimated-savings basis.

| Detector | Evidence | Estimate basis |
|---|---|---|
| Idle compute (sustained low utilization) | Utilization series summary, instance metadata | On-demand rate times idle hours |
| Unattached volumes, unused IPs, orphaned snapshots, idle load balancers | Inventory relationships (no attachment edge over a period) | List price of the resource |
| Rightsizing | Utilization percentiles versus SKU capacity | Price difference between SKUs |
| Commitment coverage and utilization | Commitment inventory and usage | Coverage gap times discount rate |
| Storage tiering | Access patterns where available | Tier price difference |
| Kubernetes over-requesting | Requests versus usage | Allocated node cost |
| Non-production schedules | Environment tags and usage by hour | Off-hours cost |

Provider-native recommendations (Compute Optimizer, Advisor, Recommender) are ingested as **evidence**. A finding may cite them, but they are not adopted as product findings without a product rule.

## 5. Cost anomalies and change attribution

- **Anomaly detection** works on daily cost facts per service, account and tag, with seasonal baselines. Anomalies are signals ([INTELLIGENCE-ARCHITECTURE](INTELLIGENCE-ARCHITECTURE.md) §5).
- **Change attribution:** "Cost of service X rose from day D" is investigated by a FinOps mechanism family, for example:
  - a scaling-limit change;
  - a new resource created;
  - a SKU change;
  - a storage class change;
  - a data-transfer route change.

  It uses the same prerequisite, ordering and abstention discipline as incident RCA. Billing granularity (hourly or daily) is a timestamp-uncertainty interval, so attributions within a billing interval stay unordered.

## 6. Budgets, governance and reporting

- Budgets and alerts per scope; showback and chargeback views.
- Tag governance findings (missing or invalid cost-allocation tags) are shared with posture management.
- The FinOps report is generated by the [reporting subsystem](REPORTING-ARCHITECTURE.md), with every figure traceable to cost lines.

## 7. Release scope

| Release | FinOps scope |
|---|---|
| CA-REL-5 (CA-MS-16) | Cost ingestion for AWS and Azure (GCP when CA-MS-14 ships); FOCUS normalization; resource attribution; basic waste detectors (unattached, idle); rightsizing; commitment analysis; anomalies; change attribution; Kubernetes allocation; showback, chargeback and budgets; FinOps report |
| CA-REL-6 | OCI and private-cloud rate cards with the additional providers (CA-MS-23) |
| CA-REL-7 | Forecasting; predictive cost risk; optimization recommendations with blast-radius assessment |
| CA-REL-8 | Human-approved execution of low-risk optimizations (for example deleting an unattached volume after a snapshot), through the remediation plane |
