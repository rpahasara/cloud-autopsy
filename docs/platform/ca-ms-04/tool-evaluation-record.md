# CA-MS-04 E-1 tool evaluation record (TR-02 to TR-06)

**Status: EVALUATION EVIDENCE ONLY; NO TOOL ADMITTED; NO TOOL APPROVED.** This records what was done under the owner's GO of 2026-12-11 ("CA-MS-04 tool evaluation, security review and final hardening", sections A to C) for the six tool versions it dispositioned for E-1. Nothing here admits a runtime dependency or a shipped component, and nothing here is a licensing, security or specialist acceptance. AI-assisted (Claude); not independent.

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

Final gate run: see [implementation record §15](implementation-record.md#ci). Integrity was verified for every artifact.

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
- **TR-05 (image SBOM) is not performed.** No image was pulled and no image SBOM was compared with the source SBOM.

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

**This is not Cosign evidence and not signed provenance for any release.** The Cosign part of AT-25 stays blocked on B-12.
