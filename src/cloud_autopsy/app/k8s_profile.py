"""Trusted Kubernetes provider profile for ``ca-adapter-protocol/0.2`` results (CA-MS-05). Provisional.

The platform validates every Kubernetes adapter result with this profile before anything is persisted:

* ``conforms``: a native object may hold only the fields of its type's reviewed projection schema
  (``k8s_adapter.specs.SCHEMAS``); anything else (an annotation, a container spec, an environment variable,
  a Secret reference, ``managedFields``) rejects the whole result with ``result_field_not_allowed``;
* ``derive``: the platform derives the relationship edges itself from the accepted objects
  (``k8s_adapter.relationships.derive``); an adapter edge that the platform does not derive identically is
  rejected (``relationship_rejected``).

These are the same reviewed, pure, first-party functions the adapter uses, imported here as code, so the
two cannot drift; the adapter's *output* is never trusted, only re-checked against them. The approved
Kubernetes registry and manifest (``core/vectors``) are loaded and pinned by digest here as well.
"""

import json
import os

from ..contracts import canonical
from ..core import protocol_v2 as P2
from ..core import registry as R
from ..worker.adapters.k8s_adapter import relationships as RL
from ..worker.adapters.k8s_adapter import specs as S

VECTORS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core", "vectors")
REGISTRY_FILE = os.path.join(VECTORS, "ca-resource-registry-0.2-k8s-core.json")
MANIFEST_FILE = os.path.join(VECTORS, "k8s-core-adapter-manifest-0.2.json")
APPROVED_REGISTRY_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "5233684fde444d663d8fc2679e00619885011e1326d272809ceab58a3903f936")
APPROVED_MANIFEST_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "3dd74e3b1a3a2a90c0815446c88b20ed1c3bf12c6400cbb009eb96d26bcf55ff")


class KubernetesProfile(P2.ProviderProfile):
    provider = "k8s"

    def conforms(self, type_key, native):
        return S.conforms(type_key, native)

    def derive(self, objects):
        return RL.derive(objects)


PROFILE = KubernetesProfile()


def load_registry():
    with open(REGISTRY_FILE, "rb") as fh:
        registry = R.load(fh.read())
    if registry.digest != APPROVED_REGISTRY_DIGEST:
        raise ValueError("the Kubernetes registry differs from the approved digest")
    return registry


def load_manifest(registry):
    with open(MANIFEST_FILE, "rb") as fh:
        doc = canonical.loads(fh.read())
    manifest = P2.decode_manifest(doc, registry)
    if manifest.digest != APPROVED_MANIFEST_DIGEST:
        raise ValueError("the Kubernetes adapter manifest differs from the approved digest")
    return manifest


def describe():
    """The reviewed type table (for documentation and tests): one row per type."""
    rows = []
    for t in sorted(S.SPECS):
        s = S.SPECS[t]
        rows.append({"type": t, "api_version": s.api_version, "kind": s.kind,
                     "scope": "namespaced" if s.namespaced else "cluster",
                     "operations": [s.list_operation, s.watch_operation],
                     "permissions": [s.permission("list"), s.permission("watch")],
                     "max_items": s.max_items,
                     "relationships": [n for n, *_ in RL.RULES.get(t, ())]})
    return json.loads(json.dumps(rows))
