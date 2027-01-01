"""Trusted AWS profile for protocol 0.4 relationship-identity results (CA-MS-06, B-1). Synthetic; provisional.

The Stage 2 profile (``aws_profile_stage2``) with five additions, all trusted configuration rather than adapter
input:

* ``derive`` is ``relationships_v4.derive`` bound to the trusted binding scope: the Stage 2 edges plus Auto
  Scaling group ``registers_with`` target group and target group ``attached_to`` load balancer, with canonical
  targets formed under that scope (the host then rebuilds and compares every CAR itself);
* ``car_target_native`` is the provider-specific native identifier check for canonical targets: an EC2
  identifier must match its type's pattern; a load balancer, target group or Auto Scaling group ARN must be
  well formed for its type and name exactly the bound partition, region and account (no cross-account,
  cross-region or cross-partition reference); an RDS instance identifier must match ``DbiResourceId``.
  Any other type is refused;
* ``relationships_observed`` keeps the B-2 target-group predicate unchanged and also requires the reference
  list behind each restored edge (``TargetGroupARNs``, ``LoadBalancerArns``) to be present in the accepted
  projection: absence is never "no references". Structural only; ``coverage_verified`` stays false;
* ``admits_resource`` (F-1) admits an Auto Scaling group or target group inventory projection without its
  reference list, which the 0.4 adapter leaves out when the provider item has none; every other inventory
  field is still required. Such a resource never supports a ``complete`` relationships claim
  (``relationships_observed``). The host can refuse a complete claim over an absent list; it cannot tell an
  adapter that read an absent field as ``[]`` from one that observed ``[]`` (truthful acquisition);
* ``bound_partition`` (F-2) reports the partition of the bound scope, which the 0.4 host compares with the
  trusted binding's partition (``protocol_v4``): ``bound_scope`` carries only the account and region.

``trusted_configuration`` (EBS-1) names the one adapter version, manifest and registry this profile was reviewed for:
results of another 0.4 adapter version are refused even when they hold only types this profile knows.

Bound to exactly one protocol version (0.4): the 0.3 host refuses this profile, and the 0.4 host refuses the
Stage 2 profile. Not used by the worker, the scheduler, an agent or the runtime.
"""

import os

from ..contracts import canonical
from ..core import protocol_v4 as P4
from ..core import registry as R
from ..worker.adapters.aws_adapter import relationships_stage2 as RL2
from ..worker.adapters.aws_adapter import relationships_v4 as RL4
from ..worker.adapters.aws_adapter import specs as S
from ..worker.adapters.aws_adapter import specs_stage2 as S2
from . import aws_profile as AP
from . import aws_profile_stage2 as AP2

REGISTRY_FILE = os.path.join(AP.VECTORS, "ca-resource-registry-0.2-aws-rel04.json")
MANIFEST_FILE = os.path.join(AP.VECTORS, "aws-ec2-adapter-manifest-0.4.json")
APPROVED_REGISTRY_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "98f82f57a95da6c69fa5028f578a413ef9b6cb7c8bdd0f96c49bb82942cc9e13")
APPROVED_MANIFEST_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "3f0b759e3f7d412518178a00d49d9e41918e54f94575ef7f9ce54efe33e57abb")
APPROVED_MANIFEST_BASE_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                                 "242192de3a774b246d51096e233659614d30b570117ac0799d4fff4916ed6e2c")
TRUSTED_CONFIGURATION = ("aws-ec2", "0.3.0", APPROVED_MANIFEST_DIGEST, APPROVED_REGISTRY_DIGEST)
ARN_TYPES = (S2.ASG, S2.LOAD_BALANCER, S2.TARGET_GROUP)
REFERENCE_LISTS = {S2.ASG: "TargetGroupARNs", S2.TARGET_GROUP: "LoadBalancerArns"}


class AwsProfileV4(AP2.AwsProfileStage2, P4.ProviderProfileV4):
    provider = "aws"
    protocols = (P4.PROTOCOL_VERSION,)

    def derive(self, objects):
        if self._scope is None:  # unbound: refused by the host before derivation; no canonical edges
            return RL2.derive(objects)
        return RL4.derive(objects, self._scope)

    def car_target_native(self, type_key, native_id):
        scope = self._scope
        if scope is None or not isinstance(native_id, str):
            return False
        if type_key in S.IDS:
            return S.text(native_id, S.IDS[type_key]) is not None
        if type_key in ARN_TYPES:
            return S2.arn_scope(native_id, type_key) == (scope.partition, scope.region, scope.account)
        if type_key == S2.DB_INSTANCE:
            return S.text(native_id, S2.DBI_RESOURCE_ID) is not None
        return False

    def relationships_observed(self, type_key, native):
        field = REFERENCE_LISTS.get(type_key)
        if field is not None and not isinstance(native.get(field), list):
            return False
        return super().relationships_observed(type_key, native)

    def admits_resource(self, type_key, operation, native):
        field = REFERENCE_LISTS.get(type_key)
        if field is None or not isinstance(native, dict) or field in native:
            return super().admits_resource(type_key, operation, native)
        return operation == S2.SPECS[type_key].list_operation and \
            S2.INVENTORY_FIELDS[type_key] - {field} <= set(native)

    def bound_partition(self):
        return None if self._scope is None else self._scope.partition

    def trusted_configuration(self):
        return TRUSTED_CONFIGURATION


PROFILE = AwsProfileV4()


def load_registry(expected_digest=APPROVED_REGISTRY_DIGEST):
    with open(REGISTRY_FILE, "rb") as fh:
        registry = R.load(fh.read())
    if registry.digest != expected_digest:
        raise ValueError("the AWS relationship-identity registry differs from the approved digest")
    return registry


def load_manifest(registry, expected_digest=APPROVED_MANIFEST_DIGEST):
    """Decode the 0.4 manifest, pinned by digest (and its 0.2 view by its own digest)."""
    with open(MANIFEST_FILE, "rb") as fh:
        doc = canonical.loads(fh.read())
    manifest = P4.decode_manifest(doc, registry)
    if manifest.digest != expected_digest or manifest.base.digest != APPROVED_MANIFEST_BASE_DIGEST:
        raise ValueError("the AWS relationship-identity adapter manifest differs from the approved digest")
    return manifest
