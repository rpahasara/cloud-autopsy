# Validation strategy

**Status: PROPOSED.** This document defines how every product claim is earned. It **does not change the CA-P2-007c protocol**:
- T1 to T7 and S1 to S2 stay unchanged;
- D12 stays locked;
- CA-DEC-006 stays Proposed;
- no independent evaluation or candidate requalification is performed or authorized here.

## 1. Claim policy

| Claim type | Allowed only with | Never allowed |
|---|---|---|
| "Capability X exists" | Implemented code on `main` and a coverage or feature status of Implemented or better | Documentation alone |
| "Capability X works on provider P for category C" | Internally verified status in [PROVIDER-COVERAGE](PROVIDER-COVERAGE.md), citing the verification evidence | "Supports P" without level and status |
| "Accurate", "correct root cause N% of the time" | An **independent** evaluation under an approved protocol, with denominators and failure cases published | Developer-authored development-set results presented as accuracy |
| "Secure", "compliant", "certified" | An external audit or certification that actually exists, scoped as issued | Any self-assessment presented as certification |
| "Production ready" | The CA-REL-4 gate in [MASTER-ROADMAP](MASTER-ROADMAP.md), passed and approved | Anything before that gate |
| "Saves $X" | Estimated savings labelled as estimates with their basis; realized savings from observed billing after change | Unqualified savings figures |
| "Universal coverage" | Every category and provider in scope verified | At any time before that |

The existing records already follow this policy. For example, the CA-P2-007 evaluations are "developer-authored development-set evidence, not independent accuracy certification".

## 2. Validation layers (V1 to V7)

Validation layers say **how a claim was checked**. They are different from **coverage levels C1 to C7** in [PROVIDER-COVERAGE](PROVIDER-COVERAGE.md), which say **what the product does** for a provider and category. Revision 1 of this package used L1 to L7 for both; those labels are retired.

```mermaid
flowchart TB
  V1["V1 Contract and unit tests: vectors, canonical bytes, rules"] --> V2["V2 Recorded-response replay: adapters and engine on fixtures"]
  V2 --> V3["V3 Disposable environments: kind clusters, then AU4 Labs sandbox accounts"]
  V3 --> V4["V4 Development-set evaluation: developer-authored scenarios"]
  V4 --> V5["V5 Independent evaluation: sealed held-out families, appointed roles, custody"]
  V5 --> V6["V6 Design-partner shadow mode: real non-production environments, no actions"]
  V6 --> V7["V7 Operational monitoring: calibration, drift, user feedback, incident reviews"]
```

| Layer | Exists today | Platform extension | Data |
|---|---|---|---|
| V1 | Yes: about 1,250 tests, vectors, independent JS vector check | Per module; tenant-isolation tests; RLS tests; adapter manifest checks | Synthetic |
| V2 | Yes: recorded Kubernetes responses and bundles | Recorded provider responses per adapter, including throttling and permission errors; schema-change fixtures | Synthetic or sanitized recordings |
| V3 | Yes: kind jobs with real RBAC and audit checks | AU4 Labs-owned sandbox accounts per cloud with scripted, synthetic workloads and failure injection; permission-denial tests with real identities. **Each sandbox account activation needs a separate GO**; none exists | Synthetic workloads in AU4-owned accounts |
| V4 | Yes: CA-P2-007a/b (41 runs, timing matrix of 45 runs), one mechanism | Scenario families per mechanism and provider; timing and coverage matrices; negative controls for every mechanism | Synthetic |
| V5 | Designed and tooled (kit 0.4-product, custody D10), **Blocked** by D1, 007c/D9, S2 and D12 | Same protocol discipline per release; independent roles; held-out families per new mechanism | Synthetic, held out |
| V6 | No | Design partners' non-production environments, read-only; outcomes compared with their own post-incident reviews | Customer, under agreement |
| V7 | No | Calibration monitoring; abstention-rate tracking; user-reported wrong conclusions as tracked defects | Customer, under agreement |

## 3. Requirements per release

| Release | Validation required to pass |
|---|---|
| CA-REL-0 | V1 to V4 for existing capabilities; CA-MS-02 independent evaluation track progressed as far as its prerequisites allow (blocked items reported, not waived) |
| CA-REL-1 | V1 to V3 for every MVP adapter and category, including health states, change alerts and recommendation rules; V4 scenario families for each new mechanism (positive, negative, gap, timing); replay determinism for all results |
| CA-REL-2 | V5 independent evaluation of the MVP mechanism catalog under an approved protocol, or an explicit owner decision to proceed with development-set evidence only and to say so to design partners; V6 starts |
| CA-REL-3 | V6 results from at least the agreed number of design partners ([CA-OQ-005](RISK-REGISTER.md)); calibration study if any confidence score is shown |
| CA-REL-4 | V5 for the commercial mechanism catalog (CA-MS-33); published evaluation summary with denominators and failure cases; V7 monitoring in place. **Currently blocked** by the CA-MS-02 prerequisites ([CA-PRISK-021](RISK-REGISTER.md)) |
| CA-REL-5 | Per capability: V1 to V3 for GCP and observability adapters; fixtures for posture rules and cost reconciliation; adversarial AI corpora before any AI release; isolation suite for multi-tenant SaaS |
| CA-REL-7 | Backtests for every predictive model; calibration curves; per-model release records; V5 for cross-provider mechanisms |
| CA-REL-8 | Remediation red-team; failure-injection tests for every action type; rollback drills; emergency-stop drills that test the stated limits |

## 4. Carrying the existing evaluation obligations

The existing independent-evaluation track is preserved as milestone **CA-MS-02**, with its prerequisites unchanged:
- 007c/D1 appointments;
- 007c/D9 trusted provisioning;
- S2 specialist acceptance;
- the D12 unlock procedure;
- K1 to K4 requalification for an R2 candidate;
- F11;
- offline image provisioning;
- the author information package;
- workload-catalog variety.

CA-MS-02 runs as a parallel track. While these prerequisites remain blocked, internal engineering foundation work and MVP development continue; CA-MS-02 remains mandatory for CA-MS-33 and therefore for CA-REL-4, and none of its gates is waived ([MASTER-ROADMAP §4](MASTER-ROADMAP.md#ca-ms-02-parallel)).

Candidate `7796c08` stays frozen, with its manifest. The platform work does not modify the product kit, the protocol or the frozen candidate. A future platform candidate is a new candidate under the same protocol rules.

## 5. AI validation

- **Validators** have their own adversarial test corpora: fake citations, out-of-run citations, wrong bundle digest, semantic overstatement, prompt injection in every field, encoded instructions, and oversized outputs (CA-TEST-SEC-002 to 004, 009).
- **Measured metrics** for AI-assisted text:
  - share of claims rejected by validation;
  - share of displayed claims later found unsupported (target: zero, matching T2's spirit);
  - injection success rate (target: zero, S1-style blocker).
- Every model or prompt change is a versioned release, evaluated on these corpora before activation.

## 6. Coverage verification

Each coverage cell (provider, category, level) needs:
- recorded-response tests;
- a sandbox-account test proving discovery and change detection, including deletion and re-creation;
- a permission test proving least privilege and denial of writes and secret reads;
- a gap test proving that throttling or denial produces typed gaps, not silent omission.

Only then may the cell be marked Internally verified.
