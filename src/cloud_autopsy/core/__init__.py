"""Platform core (CA-MS-03): provider-neutral contracts and instrumentation. All versions are provisional.

Layer rule (FND-007, enforced by ``tools/supply_chain/supply_chain.py check``, section ``layers``):
this package imports only the standard library and ``cloud_autopsy.contracts``, and never a process,
network or file-system module. It performs no I/O beyond the values passed to it.

Modules:
  errors         typed platform errors with stable reason codes
  identity       ``ca-resource-identity/0.1``: canonical ``car:`` identifiers (URM-001)
  registry       ``ca-resource-registry/0.1``: resource type registry (URM-002)
  protocol       ``ca-adapter-protocol/0.1``: adapter manifests, jobs and results (ING-001)
  observability  structured logs, correlation and trace context, metrics, redaction (FND-011)

Nothing here integrates a cloud provider. Registry entries and identity vectors for Kubernetes, AWS,
Azure and GCP are synthetic declarations, not provider integration or verified coverage.
"""

CONTRACT_STATUS = "provisional: unreviewed; synthetic vectors only; not provider integration evidence"
