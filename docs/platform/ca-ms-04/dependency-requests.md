# CA-MS-04 dependency and tool approval requests (proposed)

**Status: REQUESTS ONLY; NOTHING INSTALLED, ADMITTED OR ENABLED.** Every entry needs approval under the [tiered dependency policy](../ca-ms-01/dependency-policy.md) before use. Licences are as published by upstream and **must be confirmed by the licensing reviewer (unappointed)**. Versions are not chosen here: an approval must record the exact version and its artifact hash, digest or commit SHA at that time. No version below is a recommendation to install.

## <a id="principle"></a>1. Standard-library-first summary

| Need | Standard library or existing repository option | Tool needed? |
|---|---|---|
| Database TLS (P2) | `ssl` plus pg8000's existing `ssl_context` | No new runtime dependency. CI needs a test certificate generator (TR-01) |
| Sandbox identity, namespaces, limits (P3, P4) | `subprocess` (`user`, `group`, `extra_groups`), `os.unshare`, `resource`, `ctypes` for `prctl` and Landlock | Only for seccomp, or if the first-party launcher is judged weaker (TR-02) |
| Audit hash chain (P7) | `hashlib`, existing canonical JSON | No |
| Purge and tombstones (P8) | SQL in a new migration | No |
| Logging allowlists (P6) | First-party | No |
| SBOM (P10) | Existing `supply_chain.py sbom` (CycloneDX 1.6) | No for the source SBOM; image SBOMs would need a tool (TR-05) |
| Advisory scanning (P9) | None in the standard library; a first-party OSV client is possible (TR-03 option c) | Yes, or the first-party option |
| History secret scanning (P9) | Regex working-tree scan exists | Yes (TR-04) |
| Signing and provenance (P10) | None for asymmetric signatures | Yes (TR-06) |

## <a id="requests"></a>2. Requests

| ID | Purpose | Options and alternatives | Licence (upstream, unconfirmed) | Version and artifact pinning | Privilege | Network | Security implications | Required approval |
|---|---|---|---|---|---|---|---|---|
| TR-01 | Generate a test-only CA and server certificate per CI run for P2 | (a) `openssl` already on the GitHub runner image, used as a tool, not a dependency; (b) the PostgreSQL image's own `openssl`; (c) Python `ssl` cannot create certificates | OpenSSL: Apache-2.0 | (a) runner-provided version recorded in the job log; (b) covered by the existing image digest | None beyond the job | None | Private keys exist only in the job's temporary directory; never committed | Owner (T7, no network); security reviewer for the certificate policy; a CI workflow change approval |
| TR-02 | Seccomp and namespace sandbox for adapters (P3) | (a) first-party launcher with standard library and `ctypes` (preferred); (b) bubblewrap; (c) nsjail; (d) gVisor `runsc` (stronger, heavier); (e) firejail (not recommended: setuid design, GPL) | bubblewrap: LGPL-2.0-or-later; nsjail: Apache-2.0; gVisor: Apache-2.0; firejail: GPL-2.0 | Distribution package by exact version and hash, or source by commit SHA, built in CI; recorded in the inventory | (a) launcher with `CAP_SETUID`/`CAP_SETGID` or unprivileged user namespaces; (b) unprivileged user namespaces, or setuid in some distributions; (c) user namespaces; (d) container runtime integration | None at runtime | Kernel attack surface stays; a sandbox tool runs with elevated rights in some modes; shipped with the product (T3, `runtime-shipped`) | Owner, security reviewer and licensing reviewer (T3 shipped). LGPL and GPL options need licensing review under D2 |
| TR-03 | Advisory scanning of inventoried packages and images (P9, D6) | (a) `pip-audit`; (b) `osv-scanner`; (c) first-party standard-library client for the OSV API; (d) GitHub Dependabot alerts (a repository setting); (e) Trivy or Grype for images | pip-audit: Apache-2.0; osv-scanner: Apache-2.0; Trivy: Apache-2.0; Grype: Apache-2.0; (c): first-party | Hash-locked `==` install (a), release binary by SHA-256 (b, e), Action by commit SHA | CI job only, `contents: read` | Outbound to the advisory database (OSV, PyPI, GitHub) | Network egress from CI; an advisory feed could be spoofed or unavailable, so failure must fail closed; the result is evidence, not approval | Owner and security reviewer (T7 with network; D6). (d) is a settings change and is not authorized |
| TR-04 | Full-history secret scanning (P9, R-09) | (a) gitleaks; (b) TruffleHog (AGPL-3.0, licence concern); (c) GitHub secret scanning (G-2, already approved, execution pending as X-2) | gitleaks: MIT; TruffleHog: AGPL-3.0 | Release binary by SHA-256, or Action by commit SHA | CI job, `contents: read`, full-depth checkout | None (offline mode) | Findings may themselves contain secrets: logs must mask them | Owner (T7, offline) and security reviewer (R-09 says "subject to dependency and security review"); licensing reviewer for (b) |
| TR-05 | Image SBOMs (P10) | (a) Syft; (b) Trivy SBOM mode; (c) inventory-derived SBOM only (existing) | Syft: Apache-2.0 | Release binary by SHA-256 | CI job | Registry pulls (images already digest-pinned) | Low | Owner (T7); security reviewer if networked |
| TR-06 | Artifact signing and provenance (P10, D9) | (a) GitHub artifact attestations (`actions/attest-build-provenance`); (b) Sigstore `cosign` keyless; (c) key-based signing with a managed key; (d) SLSA GitHub generator | attest-build-provenance: MIT; cosign: Apache-2.0; SLSA generator: Apache-2.0 | Action by commit SHA; binary by SHA-256 | **Needs `id-token: write`** (a, b, d) and `attestations: write` (a). The current supply-chain check rejects any write permission | Sigstore or GitHub attestation services | Changes the workflow permission policy; keyless signing binds to the workflow identity; transparency-log entries make metadata public | Owner, security reviewer (D9), and an explicit approval to change the workflow permission rule and the workflow. Not authorized here |
| TR-07 | Connection pooler (P1 pooling tests), only if pooling is adopted | (a) none: keep direct connections (preferred for now); (b) PgBouncer | PgBouncer: ISC | Digest-pinned image | Service | Loopback | Pooling changes the identity-check model | Owner and security reviewer (T3); not needed for CA-MS-04 unless pooling is chosen |

## <a id="specialist"></a>3. Decisions that stay specialist-dependent

| Decision | Specialist | Restricted synthetic-only alternative until then |
|---|---|---|
| D6 advisory tooling and policy | Security reviewer | Keep the dated manual OSV checks; optionally the first-party OSV client in a non-required CI job, with results recorded as evidence and never as approval |
| D9 provenance and signing | Security reviewer | SHA-256 manifest of built artifacts plus the existing SBOM, published in the job summary; labelled "unsigned" |
| D3 exact Python patch pinning | Security reviewer | Record the resolved patch version in every job log |
| D10 runner exception | Security reviewer | Unchanged CI-only exception |
| Sandbox acceptance (CA-PAD-008) | Security reviewer | Synthetic adapters only, the first-party launcher, refusal when isolation is unavailable |
| TLS verification policy and certificate lifecycle | Security reviewer | Loopback-only plaintext for disposable databases; TLS tests with a throwaway CA |
| CA-DEC-005 retention and purge | Database and privacy specialist | Retention values as unaccepted configuration; purge exercised only on synthetic data |
| Licence of every tool above | Licensing reviewer | Tools used only in CI (`ci-only`, never shipped) while licences are `pending` and permissive. Copyleft options are not used |
| Tenant-authority model (RLS-01) | Security and database specialists | Alternative A documented; single-tenant deployments only |
| Workflow permission changes (TR-06) | Owner, with security reviewer | None. Signing waits |
