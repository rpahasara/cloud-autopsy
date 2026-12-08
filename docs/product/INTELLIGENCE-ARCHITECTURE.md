# Intelligence architecture

**Status: PROPOSED** (decisions [CA-PAD-010](DECISION-REGISTER.md), [CA-PAD-016](DECISION-REGISTER.md), [CA-PAD-017](DECISION-REGISTER.md), [CA-PAD-018](DECISION-REGISTER.md)).

What exists today ([CURRENT-STATE](CURRENT-STATE.md)):
- a deterministic engine with two mechanisms;
- ordering under timestamp uncertainty;
- a hypothesis ledger;
- typed abstention.

No AI is implemented, synthesis is hard-disabled in the run-plan contract, and **this document enables no model and no external AI provider.**

## 1. The authority rule

> **Only deterministic, versioned rules over cited evidence can give a hypothesis, finding or recommendation an authoritative status.** AI output is an untrusted proposal until validated, and validation can only *admit* a proposal for deterministic evaluation or attach validated text. It can never confirm, suppress or override.

This extends:
- CA-DEC-004 (model boundary);
- CA-FR-007, CA-FR-008 and CA-FR-013 (constrained synthesis, citations, abstention);
- CA-SEC-002 (no tools for model output);
- CA-SEC-012 (a result is not an approval).

| Output | Who can produce it | Who decides its status |
|---|---|---|
| Causal hypothesis status (supported, not supported, unresolved, contradicted) | Engine; AI may *propose* candidate hypotheses | Engine only |
| Incident outcome (resolved or abstained, with reasons) | Engine | Engine only |
| Finding (posture, compliance, cost) | Evaluators | Versioned rule result only |
| Anomaly or risk signal | Statistical models | Never a cause by itself; it can only trigger investigation or act as a *symptom* input |
| Narrative, summary, explanation | AI or templates | Every sentence must pass citation and fact validation, or it is not shown |
| Recommendation | Recommendation engine (rule-based), AI may propose | Deterministic preconditions and risk scoring; human approval for any action |

## 2. Components

```mermaid
flowchart LR
  subgraph Deterministic[Trusted, deterministic]
    FI[Frozen, verified input] --> ENG[Mechanism engine]
    ENG --> LED[Hypothesis ledger, gaps, contradictions, outcome]
    DET[Detectors and correlators] --> INC[Incidents]
    EVAL[Posture, compliance, cost evaluators] --> FND[Findings]
    LED & FND --> RECO[Recommendation engine]
    VAL[Validators]
  end
  subgraph Untrusted[Untrusted computation, sandboxed]
    GW[Model gateway] --> MOD[Models: local or approved external route]
    STAT[Anomaly and forecast models]
  end
  LED -->|minimized evidence view| GW
  MOD -->|typed proposals| VAL
  VAL -->|admitted candidate hypotheses| ENG
  VAL -->|validated cited text| LED
  STAT -->|signals with uncertainty| DET
```

## 3. Deterministic causal investigation

### 3.1 Extending the engine

The current engine is the foundation, kept as it is:
- versioned mechanism catalogs with explicit prerequisites;
- ordering by uncertainty intervals only;
- joins within a registry-bound scope;
- gaps that block positive conclusions;
- resolution requiring exactly one supported hypothesis;
- byte-identical replay.

It is extended as follows.

| Extension | Design |
|---|---|
| **More mechanisms** | Catalog versions add mechanism families for change-induced incidents. Examples: configuration value change, deployment or image change, scaling-limit change, network rule change, IAM permission change, certificate or credential expiry, quota exhaustion, dependency degradation, capacity exhaustion. Each declares its required evidence kinds, its prerequisites and its symptom mapping |
| **Generalized symptoms** | `SYMPTOM_BY_CONFIG_KEY` becomes a versioned symptom registry: alerts, health-check failures, error-rate or latency signals from observability queries, provider health events |
| **Scope beyond one namespace** | Joins across scopes are allowed only through relationship edges with an `observed` or `declared` basis ([UNIVERSAL-RESOURCE-MODEL](UNIVERSAL-RESOURCE-MODEL.md) §5), never by name or IP heuristics |
| **Cross-provider causal chains** | A mechanism may span providers when every link is a cited edge and every step has ordering proof. For example: an Azure NSG rule change → an AKS node unable to reach an AWS RDS endpoint via peering → connection errors. Each hop is a prerequisite, and an unknown hop makes the chain unresolved, not supported |
| **Rule profiles** | New profiles pin new catalogs. Profiles 1 to 4 are frozen and replayable |

### 3.2 Incident detection and correlation

- **Intake.** Webhooks from alerting systems (Alertmanager, CloudWatch alarms, Azure Monitor alerts, PagerDuty, Opsgenie), provider health events, and platform detectors. All are stored as evidence observations with provenance.
- **Correlation.** Signals are grouped into an incident by deterministic rules: shared resources or edges within a bounded hop count, overlapping time intervals, and a shared symptom type. The rules are versioned, and their outputs are suggestions that a user can split or merge, which is recorded.
- **Window and scope proposal.** The incident defines the investigation window and scope. The investigation then runs as today: plan, seal, engine.

### 3.3 Confidence, calibration and abstention

- The engine's statuses are **categorical**, not probabilistic. A causal claim is supported or it is not. This remains the product's authority level.
- A **calibrated confidence score** may be shown *beside* a supported conclusion, only after the [validation strategy](VALIDATION-STRATEGY.md) has calibrated it on an evaluated corpus. It never upgrades an abstention.
- **Abstention reasons** stay typed and visible. The product surfaces what evidence would resolve an abstention, for example "enable CloudTrail data events for this bucket" or "grant read on this resource type".

## 4. AI-assisted reasoning

### 4.1 Uses

| Use | Input to model | Output | Validation |
|---|---|---|---|
| Hypothesis proposal | Minimized evidence summary, incident symptoms, catalog of mechanisms | Candidate mechanism IDs with suggested scope | Must name a catalog mechanism; the engine evaluates it like any other. Free-form "causes" are not admitted |
| Evidence-gathering suggestions | Gaps and abstention reasons | Suggested additional reads | Mapped to allowlisted adapter operations only; requires user confirmation; never executed by the model |
| Narrative synthesis | Verified ledger and citations | Draft text with citation markers | Every claim sentence must reference evidence IDs in the run; fact templates checked (CA-FR-008, CA-SEC-004); unsupported text is dropped and counted |
| Explanation of findings and recommendations | Rule result and evidence | Plain-language explanation | Same citation validation; it cannot change the finding |
| Natural-language query | User question | Structured query over inventory or graph | Translated to a typed, read-only query; shown to the user before execution; scoped by RBAC |

### 4.2 Model gateway

All model traffic passes through the gateway in the `intel` process role. The gateway:
- **routes** by task to an approved model route: local model or external provider. The route registry is versioned, and each external route references its CA-DEC-004 egress approval. None exists today;
- **isolates**: no database credentials, no provider credentials, no tools with side effects, network egress only to the approved route;
- **minimizes and redacts** inputs per tenant data policy, and supports per-tenant opt-out of any external route;
- **budgets** tokens, time and cost per request and per tenant;
- **logs** prompt template version, model ID and version, input digest and output digest. Content is retained only per policy;
- **pins** prompt templates as versioned artifacts. A result records the route, model version and prompt version, so AI-assisted text is reproducible to the extent the model is.

### 4.3 Model routing and isolation policy

| Data class | Local model | External route |
|---|---|---|
| Synthetic or demo | Allowed after the CA-P2-008 approval | Allowed only with a CA-DEC-004 approval for synthetic data |
| Customer metadata (resource names, types, configuration) | Allowed under the tenant's policy | Only with a CA-DEC-004 approval naming provider, region, retention and no-training terms, plus tenant opt-in |
| Customer content (log text, payloads) | Allowed under the tenant's policy, minimized | Off by default; enterprise opt-in only |
| Secrets and credentials | Never | Never |

### 4.4 Prompt injection and adversarial telemetry

Telemetry is hostile text (CA-RISK-002, CA-THREAT-E-001):
- model inputs are serialized data, never instructions;
- models have no tools;
- outputs are typed and validated;
- injection canaries are planted in tests, extending CA-TEST-SEC-002 to 005.

A successful injection can at worst produce a proposal that the validators reject, or text that fails citation validation.

## 5. Anomaly detection and predictive intelligence

| Capability | Method (initial) | Output status |
|---|---|---|
| Metric anomaly detection | Seasonal baselines and robust statistics over derived series kept for bounded windows (CA-PAD-017) | Signal with score and uncertainty; can trigger an incident |
| Change-risk scoring | Features of a change (scope, blast radius from the graph, history of similar changes, time) | Risk signal on a change record; never a cause |
| Predictive failure | Trend extrapolation for capacity, quotas, certificate expiry, disk growth; later learned models | Forecast with interval and horizon; feeds the predictive-risk report |
| Drift detection | Deterministic comparison against declared desired state (IaC, policy) | Finding (deterministic) |

Models are versioned and evaluated before release on held-out historical data, using precision, recall and calibration. Their outputs are always labelled as predictions. Learned models train only on tenant data the tenant has allowed, and never across tenants without explicit contractual permission ([CA-OQ-006](RISK-REGISTER.md)).

## 6. Recommendations with explainable risk

A recommendation is a typed record:
- **Trigger and evidence:** the finding, incident or forecast that motivates it, with citations.
- **Proposed change:** a typed action from the action catalog. It is not free text.
- **Expected effect:** the metric and direction, with the basis (rule or evidence).
- **Risk assessment:**
  - blast radius from the dependency graph (resources and services affected);
  - reversibility of the action type;
  - preconditions;
  - change-risk score;
  - known unknowns, such as coverage gaps in the affected scope.
- **Confidence basis:** deterministic rule, or a calibrated model with its evaluation reference.
- **Status:** proposed, accepted, dismissed (with reason), planned, or executed (via the remediation plane).

Recommendations never execute. Execution follows [REMEDIATION-ARCHITECTURE](REMEDIATION-ARCHITECTURE.md).

## 7. Evaluation hooks

Every intelligence component exposes deterministic evaluation hooks:
- the engine through the existing replay and scoring;
- detectors through labelled incident sets;
- AI validators through adversarial corpora;
- predictions through backtests.

The [validation strategy](VALIDATION-STRATEGY.md) sets which evidence each claim needs.
