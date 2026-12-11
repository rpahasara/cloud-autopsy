# CA-MS-04 E-1 tool evaluation record (TR-02 to TR-06)

**Status: EVALUATION EVIDENCE ONLY; NO TOOL ADMITTED; NO TOOL APPROVED.** This records what was done under the owner's GO of 2026-12-11 ("CA-MS-04 tool evaluation, security review and final hardening", sections A to C) for the six tool versions it dispositioned for E-1. Nothing here admits a runtime dependency or a shipped component, and nothing here is a licensing, security or specialist acceptance. AI-assisted (Claude); not independent.

**Update (owner GO "CA-MS-04 restricted licence exception and DeepSeek follow-up", 2026-12-11).** Sections 1 to 5 record the previous GO, when the gate refused every tool. The owner then disposed of B-12 with a restricted amendment to X-EVAL condition 2 ([F-2 §5.3](governance-amendment-f2.md#b12-amendment)). [Section 6](#b12) records the component-level reconciliation, the Gitleaks identity, and the executions that followed. Where sections 1 to 5 say a tool was refused or not executed, they describe that earlier run.

## <a id="environment"></a>1. Environment and controls

| Control | How it is met |
|---|---|
| Disposable synthetic environment (X-EVAL 1) | GitHub-hosted `ubuntu-24.04` runners of the scratch workflow [`ca-ms-04-tool-evaluation.yml`](../../../.github/workflows/ca-ms-04-tool-evaluation.yml), triggered by pushes to `scratch/ca-ms-04-tool-evaluation` or by manual dispatch. Synthetic data only |
| Licence classified, copyleft and unknown excluded (X-EVAL 2) | [`tools/tool_eval/evaluate.py`](../../../tools/tool_eval/evaluate.py) lists every bundled component (Go build information read from the binary's bytes, the pip resolution, or the libraries the nsjail build links) and refuses execution unless every licence is on the permitted list in [`tools.json`](../../../tools/tool_eval/tools.json). Licence data: [`licences.json`](../../../tools/tool_eval/licences.json) (deps.dev, retrieved 2026-12-11 by [`licence_snapshot.py`](../../../tools/tool_eval/licence_snapshot.py); CI makes no deps.dev call) |
| Named endpoints only (X-EVAL 3) | Per tool in `tools.json`: github.com release downloads and git clone, pypi.org and files.pythonhosted.org (resolution only, nothing installed), the runner's Ubuntu archive mirror (nsjail build dependencies). No advisory, registry or signing endpoint was contacted, because no scanner, SBOM tool or signer was executed |
| Pinned by hash or commit (X-EVAL 4) | Release artifacts by SHA-256 (download refused on mismatch); nsjail and kafel by git commit (build refused on mismatch); the pip-audit wheel by hashing the bytes actually served |
| Results are evidence only (X-EVAL 5, 6) | Not a required check, not in branch protection, not on pull requests |
| Workflow permissions | Top-level `permissions: contents: read`; no `write`, no `id-token`, no repository secret, no publishing, `persist-credentials: false`, actions pinned to the inventory's full SHAs; checked by `supply_chain.py check` |

## <a id="records"></a>2. Tool records and gate decisions

**Historical table (first gate run, before B-12 was disposed).** Its "Gate decision" and "Executed" columns are **not the current status**; the current decisions are in [§6.1](#b12-components) and TR-05 in [§6.7](#b12-tr05). Integrity was verified for every artifact.

| Tool | Tag → commit | Artifact and SHA-256 (verified on download) | Licence (project) | Bundled components | Gate decision | Executed |
|---|---|---|---|---|---|---|
| nsjail 3.6 | `3.6` → `f78475530b46d0186111a9096b30725f816b55fe`; kafel `76d0f41bf3eb5c4008713d64b9767b461a9129a3` | Source build (no release binary). Built binary `2a740ac196d27176216788f6213d585cd5b5933f83f2c9bff31ce95cd64939d4` | Apache-2.0 (nsjail, kafel) | Links **libnl-3 and libnl-route-3 (LGPL-2.1)**, libprotobuf (BSD-3-Clause), zlib; platform C/C++ runtime recorded separately | **refused: licence** (LGPL-2.1) | No |
| pip-audit 2.10.1 | `v2.10.1` → `8894eb8cee033531a1fbd9f2fb160892531c14e3` | `pip_audit-2.10.1-py3-none-any.whl` `99ef3f600a317c1945f1e89e227ef26e1c2d618429b8bd3fa6f4f7c440c4611a` | Apache-2.0 | 28 resolved packages, 22 permitted: **certifi 2026.11.20 (MPL-2.0)**; boolean.py 5.0, filelock 4.5.0, idna 3.22, packaging 26.4 and pip 26.3.1 have no licence in the snapshot (unknown). The transitive resolution is not pinned and drifted between runs (idna 3.21 → 3.22, filelock 4.4.2 → 4.5.0); a reviewed evaluation would need a hash-locked requirements file | **refused: licence** | No |
| OSV-Scanner 2.7.1 | `v2.7.1` → `02f96a40691c2d155fdda799af436e111231e365` | `osv-scanner_linux_amd64` `fb7dab19a8bd9bbe5c3189f09d4b7ee1820c9553a23bac202648a56efd2f6ee8` (go1.27.3) | Apache-2.0 | 189 modules; 4 not permitted (MPL-2.0 part, CC-BY-4.0, CC-BY-SA-4.0, a GPL-2.0 tag) | **refused: licence** | No |
| Gitleaks 8.30.1 | `v8.30.1` → `83d9cd684c87d95d656c1458ef04895a7f1cbd8e` | `gitleaks_8.30.1_linux_x64.tar.gz` `551f6fc83ea457d62a0d98237cbad105af8d557003051f41f3e7ca7b3f2470eb`; member `gitleaks` `88f91962aa2f93ac6ab281d553b9e125f5197bbbce38f9f2437f7299c32e5509` (go1.24.11) | MIT | The binary was built from a file argument: its build information says `path command-line-arguments` and names no main module version, so its identity cannot be confirmed from the binary. It embeds 66 modules: 59 permitted, 5 MPL-2.0 (hashicorp errwrap, go-multierror, go-version, golang-lru/v2, hcl), 1 unknown (STARRY-S/zip), plus `gitleaks/v8@(devel)` | **refused: identity** (and licence) | No |
| Syft 1.57.2 | `v1.57.2` → `1a72047fd46c72e0a12ee77e24b23d2316753d08` | `syft_1.57.2_linux_amd64.tar.gz` `ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b` (go1.27.3) | Apache-2.0 | 296 modules; 13 not permitted or unknown (10 MPL-2.0, CC-BY-SA-4.0, a GPL-2.0 tag, 1 unknown) | **refused: licence** | No |
| Cosign 3.1.6 | `v3.1.6` → `252f10a80ba871152a12e5ee324ad1e02c85d079` | `cosign-linux-amd64` `318a99ade4156a0c4113aa983b46c0a0830fa7896a096c63121ee47b610a94c6` (go1.27.3) | Apache-2.0 | 255 modules; 12 not permitted or unknown (10 MPL-2.0, CC-BY-SA-4.0, 1 unknown) | **refused: licence** | No |
| OpenSSL 3.0.13 | Runner image | `/usr/bin/openssl` | Apache-2.0 | — | Existing test-only use (TR-01), acknowledged | Yes, test-only ([§5](#signing)) |
| PgBouncer | — | — | — | — | Deferred (TR-07) | No |

**Security advisories.** For each selected version, the GitHub security advisories of its repository and OSV were queried on 2026-12-11. No advisory affects a selected version. The Syft and Cosign advisories found affect earlier versions only; Cosign 3.1.6 is the fixed version for four advisories published 2026-12-03. No material unresolved security issue was found, so no alternative version is proposed on security grounds.

**Privileges.** nsjail needs root (sudo) on the disposable runner for namespaces, mounts and cgroups; the others run unprivileged.

**Licence blocker (B-12).** Every tool except OpenSSL is refused by the dependency policy as written: weak copyleft (MPL-2.0, LGPL-2.1), Creative Commons other than CC0, and unknown licences need the licensing reviewer, who is unappointed. The gate does not interpret: it applies the permitted list. **Owner or licensing-reviewer decision needed**, for example one of these:
1. approve evaluation-only (unshipped, not linked into the product) execution of tools whose bundled components include MPL-2.0, LGPL-2.1 (dynamically linked) or CC-BY licences for data files; or
2. keep the refusal, and keep AT-23, AT-24 and the Cosign part of AT-25 blocked.

The gate's output lists every blocking component, so a reviewer can rule component by component.

## <a id="tr02"></a>3. TR-02: sandbox comparison

nsjail was built but **not executed** (refused by the gate). The bounded synthetic probes ran against the unisolated control and the first-party prototype ([`sandbox_compare.py`](../../../tools/tool_eval/sandbox_compare.py)); the nsjail column is filled only if execution is permitted.

| Probe | Control (no isolation) | First-party prototype | Refused by |
|---|---|---|---|
| Identity (uid) | 1001 | 1001 | — (same identity: no separation) |
| Read a credential file of the worker's uid | allowed | denied (EACCES) | Landlock (path not readable), **not** identity |
| Read `/etc/passwd` | allowed | denied (EACCES) | Landlock |
| Write outside the working directory | allowed | denied (EACCES) | Landlock |
| Connect to a host loopback listener | allowed | denied (EPERM) | seccomp (sockets) |
| UDP and Unix sockets | allowed | denied (EPERM) | seccomp |
| Signal a same-uid process | allowed | denied (EPERM) | seccomp self-only signals; Landlock scoping at ABI ≥ 6 |
| ptrace a same-uid process that admits any tracer | allowed | denied (EPERM) | seccomp, Landlock |
| Read that process's `/proc/<pid>/environ` | allowed | denied (EACCES) | Landlock |
| fork | allowed | denied (EPERM) | seccomp |
| Execute a file written in the working directory | executed | denied (EACCES) | Landlock execute rule |
| Fill 24 MiB against an 8 MiB budget | allowed | stopped (`workdir_limit`) | runtime budget (polling) |
| Allocate 512 MiB against 256 MiB | allowed | denied (MemoryError) | `RLIMIT_AS` |
| Hold 200 threads | 200 | 6 | `RLIMIT_AS` |

Comparison on the GO's criteria (nsjail column from its documented design, **not observed**):

| Criterion | First-party prototype (observed) | nsjail 3.6 (design, not executed) |
|---|---|---|
| Identity separation | None: the adapter runs as the worker's uid | Drops to a chosen uid/gid; needs root or user namespaces |
| Namespaces | None | Mount, PID, network, IPC, UTS, user, cgroup |
| Filesystem confinement | Landlock allow-list; execute on two files | Mount namespace with explicit binds, tmpfs working directory |
| Syscall filtering | Fixed seccomp-BPF allow-list with self-only signals | kafel policy language |
| Process-tree containment | fork denied; no PID namespace | PID namespace; process tree ends with the jail |
| Resource limits | rlimits; working-directory budget by polling | rlimits and cgroup v2 (memory, pids, CPU) |
| Privilege requirements | None | Root (sudo) or unprivileged user namespaces |
| Maintenance burden | Project-maintained; syscall numbers per architecture | External C++ project and build; licence review needed (libnl) |

**Limitations.** No dedicated identity, no namespaces and no cgroups in the prototype. The working-directory budget can be exceeded for up to one polling interval, and it is not a filesystem quota. Signal scoping without Landlock ABI 6 relies on seccomp. The prototype is **not a verified security sandbox**, and nsjail was not observed. D-01 remains open.

## <a id="tr03"></a>4. TR-03, TR-04, TR-05: scanners and SBOM

None of pip-audit, OSV-Scanner, Gitleaks or Syft was executed, because the gate refused each ([§2](#records)). Therefore:

- **AT-23 (advisory scanning) is blocked.** What runs instead is clearly separate: the non-required `advisory-evidence` job classifies 12 deterministic synthetic fixtures (vulnerable, clean, unavailable source, failed scan, stale, mismatched inventory and malformed). Every case is classified as specified, and only the clean synthetic fixture can report `no_known_findings_in_scanned_scope`. **That job is not a security scan.** The repository's own advisory status remains `no_evidence`, which the job asserts is not reported as success.
- **AT-24 (secret history scanning) is blocked.** No synthetic history was scanned, and no repository history was scanned.
- **TR-05 (image SBOM) was not performed in that run.** No image was pulled and no image SBOM was compared with the source SBOM. *Current status: performed after the owner's exact-component disposition ([§6.7](#b12-tr05)).*

## <a id="signing"></a>5. TR-06: signature policy (Cosign refused; OpenSSL alternative)

Cosign was refused by the gate and not executed. Instead, the AT-25 signature **policy** was demonstrated with the runner's OpenSSL (TR-01, test-only), in [`signing_eval.py`](../../../tools/supply_chain/signing_eval.py) and [`test_signing_eval.py`](../../../tools/supply_chain/test_signing_eval.py). Each test generates an Ed25519 key pair in a temporary directory that is removed afterwards. No private key is written elsewhere, logged or kept. Nothing is published, and no transparency log or OIDC is used.

The provenance record (artifact digest and source SBOM digest) is signed as canonical JSON. A signature is accepted only for a trusted signer fingerprint, and only after the artifact and SBOM are checked against the record.

| Case | Result |
|---|---|
| Trusted signature, matching artifact and SBOM | Verified |
| Altered artifact (one bit) | Refused (artifact digest) |
| Altered SBOM | Refused (SBOM digest) |
| Altered provenance record | Refused (signature does not verify) |
| Signer not trusted | Refused |
| Trusted fingerprint claimed for another key | Refused |
| Corrupted signature | Refused |
| Missing signature where one is required | Refused; accepted only when not required |

**This is not Cosign evidence and not signed provenance for any release.** In that run the Cosign part of AT-25 was blocked on B-12. *Current status: performed offline under the exception ([§6.6](#b12-at25)).*

## <a id="b12"></a>6. Evaluation under the B-12 exception (second GO, 2026-12-11)

Evidence: scratch workflow run **48762255456** on `bcdc8a5` (all eight jobs succeeded) and, for TR-05 after the owner's exact-component disposition, run **48768271011** on `2574883` (all eight jobs succeeded, no skipped steps), after a first run 48761138297 on `e66f867` whose three failures are described below. Every job gates its own tool first; execution goes only through [`run_tools.py`](../../../tools/tool_eval/run_tools.py), which refuses unless the gate permitted it.

### <a id="b12-components"></a>6.1 Component-level licence and identity reconciliation

Each component that was unknown in the previous run was resolved from **exact-version** evidence: the upstream licence file at the exact tag or pseudo-version (its SHA-256 recorded) or the exact-version PyPI metadata. Missing automated metadata, an identified licence, ambiguous metadata and an actual unresolved restriction are kept apart ([`licence_resolutions.json`](../../../tools/tool_eval/licence_resolutions.json), statuses `identified`, `identified_from_metadata_text`, `identified_by_declaration`, `ambiguous_metadata_resolved`, `unresolved_policy_class`). A component is never permitted because its parent project is permissively licensed.

| Cause in the previous run | Components | Resolution |
|---|---|---|
| Name normalisation (`boolean.py` against `boolean-py`) and version normalisation (deps.dev writes `5.0` as `5.0.0`, `26.4` as `26.4.0`) | boolean.py 5.0, packaging 26.4 | Identified from exact-version PyPI metadata; normalisation is applied only where the versions are equal (a drifted version is never matched) |
| Version drift since the snapshot | idna 3.22, filelock 4.5.0, pip 26.3.1 | Identified at the exact locked version; the environment is now hash-locked, and drift is refused ([§6.2](#b12-pip)) |
| No licence file in the module (README declaration) | `mattn/go-localereader@v0.0.1` (MIT), `alibabacloud-go/cr-20160607@v1.0.1` (Apache-2.0) | `identified_by_declaration`, source URL and digest recorded |
| No snapshot entry | `STARRY-S/zip@v0.2.1` | BSD-3-Clause, licence file at the exact version |
| Multi-licence modules | `spdx/tools-golang` (`(Apache-2.0 OR GPL-2.0-or-later) AND CC-BY-4.0`), `opencontainers/go-digest` (`Apache-2.0 AND CC-BY-SA-4.0`), `modelcontextprotocol/go-sdk` (`(Apache-2.0 AND MIT) AND CC-BY-4.0`), `cyphar/filepath-securejoin` (`BSD-3-Clause AND MPL-2.0`) | Expressions evaluated with AND/OR precedence; the CC and MPL parts fall under the exception |
| Gitleaks main module (`command-line-arguments`) | `zricethezav/gitleaks/v8@(devel)` | MIT, counted only once identity is established |
| **Identified public-domain dedication** | `github.com/xi2/xz@v0.0.0-20171230120015-48954b6210f8` (in Syft) | A public-domain dedication: identified, but neither on the permitted list nor in the four families of the exception. Blocked Syft until the **owner's exact-component disposition** ([§6.7](#b12-tr05)); not classified as CC0-1.0, the Unlicense or any other standardized licence |

| Tool | Components | Permitted | Under the exception | Blocking | Decision |
|---|---|---|---|---|---|
| pip-audit 2.10.1 | 28 (hash-locked) | 27 | certifi 2026.11.20 (MPL-2.0) | — | evaluation permitted under the exception |
| OSV-Scanner 2.7.1 | 189 | 185 | 4 (MPL-2.0 part, CC-BY-4.0, CC-BY-SA-4.0) | — | evaluation permitted under the exception |
| Gitleaks 8.30.1 | 66 | 61 | 5 MPL-2.0 (HashiCorp modules) | — (with identity evidence; refused for identity without it) | evaluation permitted under the exception |
| Syft 1.57.2 | 296 | 283 | 12, then 13 with `xi2/xz` | `xi2/xz` in run 48762255456; none after the owner's disposition | refused: licence; then **evaluation permitted under the exception** (run 48768271011) |
| Cosign 3.1.6 | 255 | 244 | 11 (10 MPL-2.0, 1 CC-BY-SA-4.0) | — | evaluation permitted under the exception |
| nsjail 3.6 (source build `2a740ac1…`) | 6 (+ platform runtime) | 4 | libnl-3, libnl-route-3 (LGPL-2.1-only, dynamically linked) | — | evaluation permitted under the exception |

Integrity records of the previous run apply only to the exact matching artifacts, and each job re-verified them on download.

### <a id="b12-pip"></a>6.2 pip-audit: hash-locked environment

[`pip-audit.lock`](../../../tools/tool_eval/pip-audit.lock) pins all 28 distributions (one wheel each, `--hash=sha256`), including the approved `pip_audit-2.10.1-py3-none-any.whl` (`99ef3f60…`). The gate installs it into a disposable venv with `--require-hashes --no-deps --only-binary=:all:`, runs `pip check`, and compares the installed set with the lock; any extra or different version is `refused:drift`. Only the venv's own pip and setuptools (from the interpreter) are tolerated, and they are recorded.

### <a id="b12-gitleaks"></a>6.3 Gitleaks identity

The release binary names no main module (`path command-line-arguments`; built by goreleaser from `main.go`), and the release publishes only an unsigned checksum file and no attestations. A self-reported version string was not accepted. Identity was established by a **reproducible pinned source build**:

- toolchain `go1.24.11.linux-amd64.tar.gz`, SHA-256 `bceca00a…af65` from go.dev's published list (verified on download);
- source `gitleaks/gitleaks` tag `v8.30.1`, commit `83d9cd684c87d95d656c1458ef04895a7f1cbd8e` (verified after clone);
- the build recorded in the release binary: `-tags=gore2regex`, `-ldflags=-s -w -X=…version.Version=8.30.1`, `CGO_ENABLED=0`, `GOOS=linux`, `GOARCH=amd64`, `GOAMD64=v1`, no `-trimpath`;
- because there was no `-trimpath`, the binary embeds the maintainer's macOS build paths (`/Users/zrice/…`). Go cross-builds do not depend on the host, so the disposable runner placed the linux toolchain, module cache and source at those same paths. Modules were checked against `go.sum` and sum.golang.org.

Result: the rebuilt binary is **byte-identical** to the release member (`88f91962aa2f93ac6ab281d553b9e125f5197bbbce38f9f2437f7299c32e5509`). The gate accepts identity only from such evidence (`identity_from_evidence`); tests cover a wrong commit, a wrong toolchain and a different digest.

### <a id="b12-at23"></a>6.4 AT-23: advisory scanning of synthetic fixtures

| Case | pip-audit 2.10.1 | OSV-Scanner 2.7.1 |
|---|---|---|
| Vulnerable fixture (`requests==2.19.1`, `urllib3==1.24.1`, `jinja2==2.10`) | exit 1, completed, classified `findings` (PYSEC identifiers) | exit 1, completed, classified `findings` (GHSA identifiers) |
| Clean fixture (`sortedcontainers==2.4.0`) | exit 0, classified `no_known_findings_in_scanned_scope` | exit 0, same |
| Advisory source unreachable (proxy to a closed local port) | `scan_unavailable` | exit 127, `scan_unavailable` |
| Malformed fixture | `scan_failed` | exit 128 (no packages), `scan_failed` |

The result documents are `ca-advisory-evidence/0.1` and are classified by [`evidence.py`](../../../tools/supply_chain/evidence.py), the same classifier as the `advisory-evidence` job. **Observed defect in the first run:** pip-audit answered the "unreachable" case from its own response cache, filled by the previous case, and reported findings. Each case now has a fresh cache. Unavailability is inferred from the tool's error text (a heuristic); anything not recognised is `scan_failed`, never clean. Nothing scanned the project's own dependencies; these are fixtures.

### <a id="b12-at24"></a>6.5 AT-24: secret history scanning of a synthetic repository

| Case | Result |
|---|---|
| A runtime-generated fake GitHub token committed, then removed in a later commit | exit 2; one finding, rule `github-pat`, the introducing commit, file `config.env` |
| Clean history | exit 0, every commit scanned, clean |
| A directory that is not a repository | **Gitleaks exits 0 and reports no leaks.** The wrapper classifies it `failed`, because a clean result now also requires the reported scanned-commit count to equal Git's own count |
| The token value in any output or report | Absent (checked in memory; not printed) |

Observation: for the history with three commits Gitleaks reported two commits scanned (the deletion-only commit adds no lines). The count rule therefore fails safe: a history with such a commit and no finding would be `failed`, not clean. **No real repository history was scanned.**

### <a id="b12-at25"></a>6.6 AT-25 (Cosign part): offline signing

Cosign 3.1.6 ran inside a network namespace with no interfaces (`sudo unshare --net`, then back to the runner's uid), with ephemeral key pairs made in a temporary directory removed afterwards, `--tlog-upload=false`, no signing configuration, no OIDC and no service. The signed statement is the synthetic artifact's provenance record (binding artifact and SBOM digests), marked as a signed synthetic evaluation artifact, not release provenance. The verifier's trusted key is selected by the fingerprint recorded when the key was made, never taken from the bundle.

| Case | Result |
|---|---|
| Valid signature by the trusted key | accepted |
| Altered artifact | rejected (artifact digest and size) |
| Altered SBOM | rejected (SBOM digest) |
| Altered provenance record | rejected (signature does not verify) |
| Same record signed by an untrusted key | rejected |
| One bit of the signature flipped | rejected |
| No signature where one is required | rejected |

The first run failed before signing, because `sudo` dropped the key password from the environment; only that variable list was changed. The OpenSSL evaluation of [§5](#signing) remains separate evidence. Unsigned development artifacts, signed synthetic evaluation artifacts and production-release provenance stay distinct; no release was signed and no key was published.

### <a id="b12-tr05"></a>6.7 TR-05: image SBOM (performed, evaluation only)

**Owner disposition (GO "CA-MS-04 final Syft evaluation and acceptance preparation", 2026-12-11, section A).** `github.com/xi2/xz` at `v0.0.0-20171230120015-48954b6210f8` is classified as an **identified public-domain dedication** (`LicenseRef-public-domain-dedication`), not as CC0-1.0, the Unlicense or any other standardized licence. Authoritative licence: <https://github.com/xi2/xz/blob/48954b6210f8/LICENSE>, git blob `b56f2e6a2ca4e686c1a1a32d401fea5ff0ea6ab3` (re-read through the GitHub API on 2026-12-11; blob and text match). It is approved **only as that exact component, at that version, for evaluating Syft 1.57.2**, in the `e1-evaluation` scope, under the ten B-12 conditions ([F-2 §5.3](governance-amendment-f2.md#b12-amendment)). This grants no permission for other public-domain dedications or unidentified licences, and no admission, redistribution, shipped-dependency approval or legal acceptance. The gate enforces it from `tools.json` `evaluation_exception.exact_components`. Tests show it is refused for another tool, scope, version, component or classification ([`test_tool_eval.py`](../../../tools/supply_chain/test_tool_eval.py)).

**Gate (run 48768271011, job `image-sbom`).** Integrity: archive `syft_1.57.2_linux_amd64.tar.gz` SHA-256 `ad92bd3ec1b94a3df01d4d0aec199afa9c42b72e86da436ff5f837914d32706b` (31,486,443 bytes); binary `17cc40c1e40dbfdeb8c84b6d9928909bceb793f22e8a8023ef408625f1d96ec5`. Identity: build information names `github.com/anchore/syft` `v1.57.2`, `vcs.revision` `1a72047fd46c72e0a12ee77e24b23d2316753d08` (the pinned tag commit), `vcs.modified=false`, go1.27.3; `syft version` reports the same. Licences: 296 components, 283 permitted, 13 under the exception (10 MPL-2.0 or with an MPL part, 2 Creative Commons expressions, `xi2/xz` by exact approval), **none blocking**. Decision: `evaluation_permitted_under_exception`.

**Scans.** Format CycloneDX JSON **1.6** (`cyclonedx-json@1.6`) plus Syft's native JSON for the source metadata. Nothing was published; the SBOMs stayed in the runner, and only their digests and summaries are recorded.

| | Image | Source tree | Inventory-derived reference |
|---|---|---|---|
| Input | `docker.io/library/postgres:18.6-trixie@sha256:e3d24f6906d0760bf4da0dae872415391ededefad23fd471c47dc53b0ddf3c42` (the index digest used by `db-integration`), pulled from the registry | `dir:` checkout of `2574883`, `.git` excluded | [`supply-chain/sbom.cdx.json`](../../../supply-chain/sbom.cdx.json) |
| Platform | `linux/amd64`, manifest `sha256:e923a22ac074261dd73970c57edf659475bf0497cb9456f17d98ed7cdd3ca913` (OCI manifest), image ID `sha256:8bca9649e52d948114ccc8164b55b7ab26b64e729893e420114bb5c87bf7c7cc`, 456,680,169 bytes | — | — |
| Components | 7,482: 145 Debian packages, 4 Go modules, 1 operating system, 7,332 files | 15: 5 PyPI, 6 GitHub Actions references, 4 files | 16 |
| With licence metadata | 146 (all 145 Debian packages and the OS entry) | **0** | 16 |
| Dependency relationships | 132 | 0 | 0 |
| SBOM SHA-256 (this run) | `614e5f4ef51b98e000101c081e19e6669f8e83eb27bf6f1ecd65ecf10a67d366` (2,408,313 bytes) | `24d2a18323901977f19818ebf501d3cee3c10f5db8f3c1baded8a3a5ab8515b5` (13,432 bytes) | `0d8a3546d975ac783f94ac432ce718c59056550ec33643610b8c360740c6157d` (LF) |
| Errors | none (exit 0, empty stderr) | none | — |

**Comparison with the inventory-derived SBOM.** Matching is by package URL type and name, then version.

| Inventory component | In the image SBOM | In the source SBOM | Why |
|---|---|---|---|
| `pg8000` 1.31.6 (direct) | absent | same version | The image does not contain the driver; the source scan reads `requirements-db.txt` |
| `scramp` 1.5.0, `asn1crypto` 1.5.1, `python-dateutil` 2.9.0.post0, `six` 1.17.0 (transitive, by the inventory's purposes) | absent | same version | As above. **Direct and transitive are not distinguished by Syft**: a requirements file has no graph, so all five appear as peers with no relationships. Only the inventory records which is direct |
| `actions/checkout` v4.2.2, `actions/setup-python` v5.6.0 | absent | found, three times each (once per workflow), by tag | Syft records the tag; the inventory pins the commit. Same release, but the scan does not verify the pin |
| `postgres` 18.6-trixie | the scan subject, decomposed into its packages | absent | The inventory lists the image as one component; the image SBOM lists its contents |
| `kindest/node`, `registry.k8s.io/pause` (2), `docker.io/library/python` | not scanned | absent | Other images, referenced in workflows and kind configurations; not scanned in this evaluation |
| CPython, kind, kubectl, GitHub-hosted runner | — | — | Platform entries without a package URL; not comparable |

**Additional components.** The image SBOM has 149 package components the inventory does not list. 145 are Debian packages of the image's operating system (Debian 13; PostgreSQL itself as `postgresql-18` `18.6-1.pgdg13+2`, with the client, JIT and common packages). 4 are Go modules from `gosu` 1.19.0 (with Go standard library 1.24.6, `golang.org/x/sys` v0.1.0 and `moby/sys/user` v0.1.0). The inventory does not list them because it records what the project pins, a CI-only image by digest, not the image's contents. **This difference is expected and is not a defect.** The source SBOM has no component that the inventory lacks. `tools/tool_eval/pip-audit.lock` (the evaluation tool's own lock) was not catalogued, because its file name does not match Syft's requirements patterns.

**Licence metadata.** In the image, every Debian package carries licence data from its copyright file. The most frequent are GPL-2.0-only (90), GPL-2.0-or-later (78), BSD-3-Clause (56), GPL-3.0-only (51), LGPL-2.1-only (49) and GPL-3.0-or-later (49); packages often list several. These are the licences of a CI-only database image used unmodified for testing; they are not a licence review and do not change the image's inventory disposition. The source SBOM has **no** licence data (nothing is installed), so the inventory's reviewed licence entries are the only source for those components.

**Limitations.** Each SBOM is a list of components and versions. It **does not show that any component is free of vulnerabilities**, and no advisory database was consulted here. The SBOMs are not reproducible byte for byte: the run on `51be23a` (48768089208) produced different digests (`19c7bf9d…`, `d31ac23a…`) for the same content, because CycloneDX output carries a serial number and a timestamp. One platform (`linux/amd64`) was scanned. Debian licence data comes from Syft's reading of copyright files, not from a licence review. Other CI images were not scanned. This is E-1 evidence: Syft is not admitted, and the SBOMs are not release SBOMs.

### <a id="b12-tr02"></a>6.8 TR-02: nsjail compared with the first-party prototype (observed)

nsjail 3.6 ran as root (sudo) on the disposable runner, dropping to uid/gid 65534 without a user namespace, with new mount, PID, network, IPC and UTS namespaces, read-only binds, an 8 MiB tmpfs working directory, rlimits, cgroup v2 limits (`pids.max` 32, `memory.max` 512 MiB; the runner allowed them) and the kafel policy `deny_sockets_tracing_and_processes`.

| Probe | Control | First-party prototype | nsjail 3.6 |
|---|---|---|---|
| Identity (uid) | 1001 | 1001 | **65534** |
| Read a credential file of the worker's uid | allowed | denied (EACCES, Landlock) | denied (EACCES: identity) |
| Read `/etc/passwd` | allowed | denied (EACCES) | denied (ENOENT: not mounted) |
| Write outside the working directory | allowed | denied (EACCES) | denied (EROFS) |
| Loopback TCP, UDP and Unix sockets | allowed | denied (EPERM) | denied (EPERM) |
| Signal a same-uid process | allowed | denied (EPERM) | denied (ESRCH: PID namespace) |
| ptrace a same-uid process | allowed | denied (EPERM) | denied (EPERM) |
| Read that process's `/proc/<pid>/environ` | allowed | denied (EACCES) | denied (ENOENT) |
| fork | allowed | denied (EPERM) | denied (EPERM) |
| Execute a file written in the working directory | executed | denied (EACCES) | **executed** (tmpfs allows execution in this configuration) |
| Execute an anonymous memory file (CA-AIR-003 ISO-01) | executed, socket allowed | denied at `memfd_create` (EPERM) | **executed**, its socket refused (kafel) |
| Signal the launching parent (ISO-02) | allowed | denied (EPERM) | not addressable: the parent is outside the PID namespace |
| Fill 24 MiB against an 8 MiB bound | allowed | stopped (`workdir_limit`, polling budget) | denied (**ENOSPC**: filesystem capacity) |
| Allocate 512 MiB against 256 MiB | allowed | denied (MemoryError) | denied (MemoryError) |
| Hold 200 threads | 200 | 6 (address space) | 13 (address space and `pids.max`) |

What each control is, kept apart as the GO requires:

| Control | First-party prototype | nsjail as configured |
|---|---|---|
| Separate worker and relay identities | Provided by deployment, not the prototype: distinct OS users per process role were tested on the disposable runner (`privileged-identity`, CA4-GPT-006) | Not applicable (nsjail jails the adapter) |
| Separate adapter and worker identities | **No**: the adapter keeps the worker's uid | **Yes**: uid/gid 65534 |
| Per-process limits | rlimits (address space, CPU, descriptors, file size) | rlimits |
| Aggregate cgroup limits | **None** | Per jail (`pids.max`, `memory.max`). Across concurrent jails there is still no aggregate unless a parent cgroup is configured; that was not done |
| Working-directory bound | Runtime **polling budget**, exceeded for up to one interval; **not a filesystem quota** | tmpfs size: a real filesystem capacity bound (ENOSPC) |
| Filesystem confinement | Landlock allow-list | Mount namespace, read-only binds, tmpfs |
| Execution of new code | Only the interpreter and the loader; memory files denied by seccomp | Any file in the tmpfs and memory files, under the same kafel policy and identity |

**Conclusions, with limits.** nsjail adds what the prototype lacks (a distinct identity, namespaces, cgroups and a real filesystem capacity bound), and the prototype denies execution of new code more tightly than this nsjail configuration. Neither is a verified sandbox. nsjail would need root or user namespaces and an external C++ build with libnl, which is admitted here for E-1 evaluation only. **nsjail is not adopted as a product runtime dependency.** A design that meets the GO's identity, cgroup and quota criteria would need an unadmitted component (nsjail, or another privileged supervisor). The admission request is in [implementation record §17](implementation-record.md#b12-followup), and that runtime criterion stays outstanding (D-01).
