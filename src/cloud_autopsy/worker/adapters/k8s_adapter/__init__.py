"""First-party Kubernetes adapter for ``ca-adapter-protocol/0.2`` (CA-MS-05, ING-004/005). Synthetic only.

Standalone on purpose, like ``synthetic_adapter.py``: it imports only the standard library and its own
modules, so it can run inside the adapter runtime's isolation prototype, which lets a child read nothing
of the product package beyond ``worker/adapters``. The trusted platform validates every result it
produces (``core.protocol_v2`` and ``worker.k8s_verify``) before anything is persisted; nothing here
touches a database.

Modules:
  specs          resource types: API group and version, scope, paths, operations, permissions,
                 safe field projection schemas, limits, relationships and change support
  requests       the exhaustive request allowlist; authorization is checked before a path is built
  continuity     bounded list and watch acquisition with typed gaps (C1, C2)
  relationships  normalized Kubernetes relationship edges with their basis and evidence (C3)
  adapter        job document in, result document out
  fixtures       recorded synthetic responses and a scripted transport for them
  permissions    minimal RBAC templates (data only; nothing is applied anywhere)

Network access exists only through a transport object passed in by the caller. Inside the worker
runtime that is always the fixture transport (no sockets); live acquisition happens only in the
outbound-only agent (``cloud_autopsy.agent``) through the collector's loopback-only HTTPS transport.
"""

ADAPTER_ID = "k8s-core"
ADAPTER_VERSION = "0.1.0"
