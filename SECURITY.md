# Security Practices (Phase 1 Draft)

Cloud Autopsy is pre-production planning work. It has no claimed certification, production security approval, SLA, or customer-data authorization.

## Phase 1 security principles

- Read-only and least-privilege access.
- No autonomous remediation or production write tools.
- External evidence and model output are untrusted.
- Evidence provenance and raw/derived separation.
- Data minimization; synthetic fixtures by default.
- Explicit gaps and abstention over fabricated certainty.
- Security requirements and tests are traceable to issues and scenarios.

## SSDLC expectations

- Requirements and threat-model review before implementation.
- ADRs for consequential security/architecture choices.
- Peer review for changes to trust boundaries, scoring, ground truth, or access.
- Dependency pinning/review and secret scanning before implementation artifacts land.
- Tests for prompt injection, citation forgery, approval bypass, oversized input, and connector partial failure.
- Measured gate results retained with versions; failures are reported.

## Secrets and data

Do not commit credentials, customer telemetry, personal data, or production exports. Phase 1 should use synthetic or explicitly authorized sanitized fixtures. A formal disclosure channel will be established before public release or external testing; do not claim one exists yet.

## Repository visibility

**This repository is public** (verified through the GitHub API on 2026-12-09). Everything committed to any branch, tag or pull request, including its full history, should be treated as publicly readable. Earlier versions of this file described the repository as private; that statement is superseded. The [Phase 1 setup audit](docs/reviews/phase1-setup-audit.md) keeps its original wording with a dated addendum.

## Vulnerability reporting

No formal disclosure process or private reporting channel exists yet. GitHub private vulnerability reporting is **not enabled** for this repository (verified 2026-12-09). A vulnerability disclosure policy and security contact are required before any external user ([CA-PRQ-PSEC-003](docs/product/PRODUCT-REQUIREMENTS.md)). Until then, contact the repository owner privately, not through a public issue, pull request or discussion. Do not place sensitive exploit details anywhere public.

## No signoff by merge

Merging this file or closing related issues does not constitute security approval or risk acceptance.
