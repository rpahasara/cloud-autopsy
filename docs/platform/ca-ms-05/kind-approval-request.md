# CA-MS-05: approval request for one new kind CI job (not executed)

**Status: REQUEST ONLY. No workflow file is changed by CA-MS-05.** The GO allows existing kind jobs and synthetic fixtures, and requires the exact approval request if more CI infrastructure is needed. Closing receiving gate G2 of the [implementation record](README.md#gates) needs one new job; this document is that request.

## <a id="request"></a>1. What is requested

Add one job, `k8s-adapter-kind`, to `.github/workflows/spike-ci.yml`. It runs only on `pull_request` and `workflow_dispatch`, like the four existing kind jobs. It would be a new required check only if the owner decides so separately. **The existing jobs, their manifests and their steps stay unchanged.**

| Item | Value |
|---|---|
| Runner | `ubuntu-24.04`, timeout 30 minutes, `permissions: contents: read` (workflow default) |
| Tools | The same pinned kind `v0.33.0` and kubectl `v1.37.0` binaries, with the same SHA-256 checks as `collector-kind`; the same `deploy/kind/cluster.yaml` (node image pinned by digest) |
| Path filter | Runs its steps when `src/cloud_autopsy/worker/adapters/k8s_adapter/`, `src/cloud_autopsy/core/protocol_v2.py`, `src/cloud_autopsy/app/k8s_agent.py`, `deploy/kind/ca-ms-05/`, `tests/kind/` or `.github/workflows/` change, or on manual dispatch; otherwise it reports a skipped step |
| Fixture manifests | `deploy/kind/ca-ms-05/namespaced.yaml`, `cluster.yaml`, `workloads.yaml` (already committed; separately identified; pinned `registry.k8s.io/pause:3.9` image by digest) |
| Credentials | Two ephemeral ServiceAccount tokens created with `kubectl create token --duration=30m` inside the disposable cluster (`ca-k8s-core` namespaced, `ca-k8s-core-cluster` for Nodes only), written to a 0700 temporary directory and deleted with the cluster. No repository secret, no kubeconfig of the developer, no external cluster |
| Network | The API server on the runner's loopback interface only (the collector's loopback boundary stays effective) |

## <a id="steps"></a>2. Steps the job would run

1. Check out, verify and install kind and kubectl (copy of the `collector-kind` steps).
2. Create the disposable cluster; apply the three CA-MS-05 manifests; wait for the workloads.
3. Run a new kind test module (`tests/kind/test_ca_ms05_kind.py`, to be added with the job) that uses the agent's loopback mode and the collector's verified-TLS transport to acquire every namespaced type in `ca-ms05-a` and Nodes under a grant, and validates the results with protocol 0.2 and the trusted profile.
4. Real-token 403 tests with the namespaced token: create, update, patch and delete on each type; get and list on Secrets and ConfigMaps; exec, attach, port-forward and proxy on a pod; token creation; impersonation; a cluster-scoped list other than Nodes. Each must return 403. A watch with the cluster token on any namespaced type must return 403.
5. A watch scenario: scale a Deployment, delete and recreate a Pod, and assert observed changes; force a 410 by compacting is **not** attempted (not reliable on kind); expiry stays fixture-verified.
6. Delete the cluster and the token directory in an `always()` step.

## <a id="limits"></a>3. What approval would and would not establish

Passing this job would establish **disposable-cluster verification on kind v1.37.0 only**, with synthetic workloads. It would not establish support for other Kubernetes versions, managed distributions, real clusters, the in-cluster agent mode or production readiness. It does not change any existing job, required check or branch protection.

## <a id="decision"></a>4. Decision requested

Approve or decline adding the job exactly as described, as a separate workflow-change GO. Until then, the CA-MS-05 coverage for the eight new types stays "mock or fixture verified".
