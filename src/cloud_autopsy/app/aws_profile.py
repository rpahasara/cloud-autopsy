"""Trusted AWS provider profile for ``ca-adapter-protocol/0.2`` results (CA-MS-06 Tier 1 synthetic stage).

Provisional, unreviewed, synthetic only. The platform validates every AWS adapter result with this profile
before anything is persisted:

* ``conforms``: a native object may hold only its type's reviewed projection (``aws_adapter.specs``); any other
  field (tags, user data, IP addresses, IAM ARNs, security-group rules, CloudTrail request parameters or
  identities) rejects the whole result with ``result_field_not_allowed``;
* **binding scope**: a profile bound to a binding (``for_binding``) also rejects any availability zone outside
  the binding's region. Account scope needs no field check: the projection carries no account-bearing field,
  and identities come only from the trusted binding (``registry.extract``);
* ``derive``: the platform derives relationship edges itself (``aws_adapter.relationships.derive``); an
  adapter edge that the platform does not derive identically is rejected (``relationship_rejected``).

The approved AWS registry and manifest (``core/vectors``) are pinned by digest here. Approval means: reviewed
for this synthetic stage only. Nothing here is an IAM, sandbox or production verification.
"""

import os

from ..contracts import canonical
from ..core import protocol_v2 as P2
from ..core import registry as R
from ..worker.adapters.aws_adapter import relationships as RL
from ..worker.adapters.aws_adapter import specs as S

VECTORS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "core", "vectors")
REGISTRY_FILE = os.path.join(VECTORS, "ca-resource-registry-0.2-aws-ec2.json")
MANIFEST_FILE = os.path.join(VECTORS, "aws-ec2-adapter-manifest-0.2.json")
APPROVED_REGISTRY_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "abcd2b9fa5af0f328367d54b9a90bad0cb97882d3ef88e4250ab2bfe26f29256")
APPROVED_MANIFEST_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "cf9a19fdb2beb37f95ea59b8dd225dbb4d54412e04bb6d61e69af56c44d41252")
_ZONE_FIELDS = {S.INSTANCE: ("Placement", "AvailabilityZone"), S.SUBNET: ("AvailabilityZone",)}


def _zone(type_key, native):
    path = _ZONE_FIELDS.get(type_key)
    value = native
    for part in path or ():
        value = value.get(part) if isinstance(value, dict) else None
    return value


class AwsProfile(P2.ProviderProfile):
    """Unbound: allowlist and derivation only. ``for_binding`` returns the profile the platform uses."""

    provider = "aws"
    region = None

    def conforms(self, type_key, native):
        if not S.conforms(type_key, native):
            return False
        if self.region is not None and type_key in _ZONE_FIELDS:
            zone = _zone(type_key, native)
            if zone is not None and not S.az_in_region(zone, self.region):
                return False
        return True

    def derive(self, objects):
        return RL.derive(objects)

    # AWS-GPT-003: narrow the generic protocol 0.2 checks for this provider only (Kubernetes is unaffected).
    def admits_resource(self, type_key, operation, native):
        return S.is_inventory(type_key, operation, native)

    def admits_change(self, type_key, operation, native):
        return S.is_change(type_key, operation, native)

    def admits_coverage(self, type_key, basis, mode):
        return basis in S.COVERAGE_BASES

    def for_binding(self, binding):
        """A profile that also enforces the binding's region. ``binding`` is trusted configuration."""
        if binding.provider != self.provider or len(binding.scope) != 2 or \
                S.text(binding.scope[0], S.ACCOUNT) is None or S.text(binding.scope[1], S.REGION) is None:
            raise ValueError("an AWS binding is scoped to one account and one region")
        bound = AwsProfile()
        bound.region = binding.scope[1]
        return bound


PROFILE = AwsProfile()


def load_registry():
    with open(REGISTRY_FILE, "rb") as fh:
        registry = R.load(fh.read())
    if registry.digest != APPROVED_REGISTRY_DIGEST:
        raise ValueError("the AWS registry differs from the approved digest")
    return registry


def load_manifest(registry):
    with open(MANIFEST_FILE, "rb") as fh:
        doc = canonical.loads(fh.read())
    manifest = P2.decode_manifest(doc, registry)
    if manifest.digest != APPROVED_MANIFEST_DIGEST:
        raise ValueError("the AWS adapter manifest differs from the approved digest")
    return manifest


def permission_template(manifest):
    """Least-privilege IAM policy document for the manifest's read actions (a design artefact for the future
    sandbox stage; not applied anywhere and not an IAM authorization test). Describe and LookupEvents
    actions do not support resource-level permissions, so ``Resource`` is ``*`` and the region is constrained
    with ``aws:RequestedRegion``; the region value is filled in per binding when the policy is deployed."""
    actions = sorted({p for perms in manifest.operation_permissions.values() for p in perms})
    return {"Version": "2012-10-17",
            "Statement": [{"Sid": "CloudAutopsyReadOnlyEc2Inventory", "Effect": "Allow", "Action": actions,
                           "Resource": "*",
                           "Condition": {"StringEquals": {"aws:RequestedRegion": "${binding_region}"}}}]}
