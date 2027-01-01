"""Trusted AWS Stage 2 provider profile for ``ca-adapter-protocol/0.3`` (``restricted-1``). Synthetic only.

Provisional, unreviewed. A separate trusted profile (D-S2-1): the approved EC2 registry, manifests, digests and
profiles (``aws_profile``, ``aws_profile_v3``) are unchanged and still describe only the four EC2 types. This
profile admits results of the Stage 2 manifest (``aws-ec2`` adapter version ``0.2.0``, protocol 0.3, registry
``aws-stage2-registry``), both pinned here by digest and named in ``trusted_configuration``: the 0.3 host
(``core.protocol_v3``) refuses every other configuration, and refuses this one under the WP4-A profile.

What the host admits:

* **Types and projections**: the eight registered types, each only in its reviewed projection
  (``specs_stage2.conforms``: sensitive fields, free text, DNS names, addresses, endpoints, secrets, KMS IDs,
  roles, certificates and tags cannot appear); an inventory resource comes from its type's listing operation
  and carries its full projection; a change names only the identifier.
* **Scope**: bound to the trusted binding (``for_binding``), every ARN of a projection must carry the binding's
  partition, region and account, and every zone must be in its region (EC2 types: the 0.2 rule). The 0.3 host
  compares this profile's own scope and partition with the binding (``bound_scope``, ``bound_partition``).
* **Relationships**: derived by the host (``relationships_stage2.derive``); an adapter edge the host does not
  derive identically is refused.
* **Events and lifecycle**: CloudTrail ``LookupEvents`` events of the reviewed table only (EC2, ELBv2, Auto
  Scaling and RDS calls), outcome ``accepted`` or ``failed``, empty ``native``, GUID event identifier. Every
  accepted call supports one ``requested`` change of its one type; a failed call supports none; only an EC2
  instance observed ``terminated`` supports ``deleted``/``observed_state``. No completed transition, no
  deletion from absence, no inferred change.
* **Coverage**: never ``event_continuity`` or ``sampled``; health is observed only for EC2 instances (the four
  Stage 2 types declare health without operations, so their only admissible health outcome is ``unsupported``).
* **Actors and time**: as the WP4-A profile (``restricted-1``: no actor scheme, no principal, occurrence
  ``aws.cloudtrail.event_time`` only, no clock domain declared).

B-2 (corrected): ``relationships_observed`` refuses a ``complete`` target-group relationships claim when the
accepted projection shows incomplete member discovery (``specs_stage2.targets_observed``: non-instance type,
no ``Targets``, a list at the bound, contradictory entries). This is a structural check on received evidence,
not proof of acquisition completeness: omitted or fabricated well-formed members are not detectable here, and
``coverage_verified`` stays false.
"""

import os

from ..contracts import canonical
from ..core import protocol_v3 as P3
from ..core import registry as R
from ..worker.adapters.aws_adapter import relationships_stage2 as RL2
from ..worker.adapters.aws_adapter import specs as S
from ..worker.adapters.aws_adapter import specs_stage2 as S2
from . import aws_profile as AP
from . import aws_profile_v3 as AP3

REGISTRY_FILE = os.path.join(AP.VECTORS, "ca-resource-registry-0.2-aws-stage2.json")
MANIFEST_FILE = os.path.join(AP.VECTORS, "aws-ec2-adapter-manifest-0.3-stage2.json")
APPROVED_REGISTRY_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "5f34d95327529495bb2a5bfba1699c4a23100229a879eac726620be1fd577f7a")
APPROVED_MANIFEST_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "ba9defb747937d5742ffdc541db843cf27bad9689e52020746c686bb71536067")
APPROVED_MANIFEST_BASE_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                                 "416ae06f9cd357c3438e5db12aaab7d353adcf0a72a1acab7800a1d7a6f1b5be")
TRUSTED_CONFIGURATION = ("aws-ec2", "0.2.0", APPROVED_MANIFEST_DIGEST, APPROVED_REGISTRY_DIGEST)
SOURCE, ID_SCHEME, EVENT_TIME, EVENT_ID = AP3.SOURCE, AP3.ID_SCHEME, AP3.EVENT_TIME, AP3.EVENT_ID
EC2, ELB, AUTOSCALING, RDS = ("ec2.amazonaws.com", "elasticloadbalancing.amazonaws.com",
                              "autoscaling.amazonaws.com", "rds.amazonaws.com")


def _requested(type_key, change):
    return frozenset({(type_key, change, "requested")})


# Reviewed lifecycle table: (service, call) -> admissible (type, change, effect). Kept apart from the adapter's
# table on purpose (trusted configuration); a test checks that the two agree.
CHANGE_SEMANTICS = {
    **{(EC2, name): claims for name, claims in AP3.CHANGE_SEMANTICS.items()},
    (ELB, "CreateLoadBalancer"): _requested(S2.LOAD_BALANCER, "added"),
    (ELB, "DeleteLoadBalancer"): _requested(S2.LOAD_BALANCER, "deleted"),
    (ELB, "ModifyLoadBalancerAttributes"): _requested(S2.LOAD_BALANCER, "modified"),
    (ELB, "SetSecurityGroups"): _requested(S2.LOAD_BALANCER, "modified"),
    (ELB, "SetSubnets"): _requested(S2.LOAD_BALANCER, "modified"),
    (ELB, "CreateTargetGroup"): _requested(S2.TARGET_GROUP, "added"),
    (ELB, "DeleteTargetGroup"): _requested(S2.TARGET_GROUP, "deleted"),
    (ELB, "ModifyTargetGroup"): _requested(S2.TARGET_GROUP, "modified"),
    (ELB, "RegisterTargets"): _requested(S2.TARGET_GROUP, "modified"),
    (ELB, "DeregisterTargets"): _requested(S2.TARGET_GROUP, "modified"),
    (AUTOSCALING, "CreateAutoScalingGroup"): _requested(S2.ASG, "added"),
    (AUTOSCALING, "DeleteAutoScalingGroup"): _requested(S2.ASG, "deleted"),
    (AUTOSCALING, "UpdateAutoScalingGroup"): _requested(S2.ASG, "modified"),
    (AUTOSCALING, "SetDesiredCapacity"): _requested(S2.ASG, "modified"),
    (RDS, "CreateDBInstance"): _requested(S2.DB_INSTANCE, "added"),
    (RDS, "DeleteDBInstance"): _requested(S2.DB_INSTANCE, "deleted"),
    (RDS, "ModifyDBInstance"): _requested(S2.DB_INSTANCE, "modified"),
    (RDS, "RebootDBInstance"): _requested(S2.DB_INSTANCE, "modified"),
    (RDS, "StartDBInstance"): _requested(S2.DB_INSTANCE, "modified"),
    (RDS, "StopDBInstance"): _requested(S2.DB_INSTANCE, "modified"),
}
EVENT_OUTCOMES = AP3.EVENT_OUTCOMES


class AwsProfileStage2(P3.ProviderProfileV3):
    provider = "aws"

    def __init__(self, scope=None):
        self._scope = scope  # S2.Scope of the trusted binding, or None (unbound: refused by the 0.3 host)

    def for_binding(self, binding):
        if binding.provider != self.provider or len(binding.scope) != 2 or \
                S.text(binding.scope[0], S.ACCOUNT) is None or S.text(binding.scope[1], S.REGION) is None or \
                S.text(binding.partition, S2.PARTITION) is None:
            raise ValueError("an AWS binding is scoped to one partition, account and region")
        return type(self)(S2.Scope(binding.partition, binding.scope[0], binding.scope[1]))

    def bound_scope(self):
        return None if self._scope is None else (self._scope.account, self._scope.region)

    def bound_partition(self):
        return None if self._scope is None else self._scope.partition

    def trusted_configuration(self):
        return TRUSTED_CONFIGURATION

    def conforms(self, type_key, native):
        if type_key in S.SPECS:
            ec2 = AP.PROFILE if self._scope is None else AP.PROFILE.for_binding(_Binding(self._scope))
            return ec2.conforms(type_key, native)
        if not S2.conforms(type_key, native):
            return False
        return self._scope is None or S2.in_scope(type_key, native, self._scope)

    def derive(self, objects):
        return RL2.derive(objects)

    def admits_resource(self, type_key, operation, native):
        return S2.is_inventory(type_key, operation, native)

    def admits_change(self, type_key, operation, native):
        return S2.is_change(type_key, operation, native)

    def admits_event(self, source, operation, service, name, outcome):
        return source == SOURCE and operation == S.EVENT_SOURCE and (service, name) in CHANGE_SEMANTICS and \
            outcome in EVENT_OUTCOMES

    def event_id_pattern(self, id_scheme):
        return EVENT_ID if id_scheme == ID_SCHEME else None

    def records_actors(self, source):
        return source == SOURCE

    def change_semantics(self, source, service, name, outcome):
        if source != SOURCE or outcome != "accepted":
            return frozenset()
        return CHANGE_SEMANTICS.get((service, name), frozenset())

    def state_supports(self, type_key, change, effect, resource_native):
        return AP3.PROFILE.state_supports(type_key, change, effect, resource_native)

    def admits_coverage(self, type_key, capability, outcome, basis, mode):
        return basis not in ("event_continuity", "sampled")

    def relationships_observed(self, type_key, native):
        """B-2: a target group's members must be observably complete for a complete relationships claim."""
        if type_key == S2.TARGET_GROUP:
            return S2.targets_observed(native)
        return AP3.PROFILE.relationships_observed(type_key, native)

    def health_observed(self, type_key, native):
        return AP3.PROFILE.health_observed(type_key, native)

    def occurrence_kinds(self, source):
        return (EVENT_TIME,) if source == SOURCE else ()


class _Binding:
    """The two attributes ``AwsProfile.for_binding`` reads, from an already-validated trusted scope."""

    provider = "aws"

    def __init__(self, scope):
        self.scope = (scope.account, scope.region)


PROFILE = AwsProfileStage2()


def load_registry(expected_digest=APPROVED_REGISTRY_DIGEST):
    with open(REGISTRY_FILE, "rb") as fh:
        registry = R.load(fh.read())
    if registry.digest != expected_digest:
        raise ValueError("the AWS Stage 2 registry differs from the approved digest")
    return registry


def load_manifest(registry, expected_digest=APPROVED_MANIFEST_DIGEST):
    """Decode the Stage 2 0.3 manifest, pinned by digest (and its 0.2 view by its own digest)."""
    with open(MANIFEST_FILE, "rb") as fh:
        doc = canonical.loads(fh.read())
    manifest = P3.decode_manifest(doc, registry)
    if manifest.digest != expected_digest or manifest.base.digest != APPROVED_MANIFEST_BASE_DIGEST:
        raise ValueError("the AWS Stage 2 adapter manifest differs from the approved digest")
    return manifest


def permission_template(manifest):
    """Least-privilege IAM policy document for the Stage 2 manifest's read actions (design artefact; not applied
    anywhere and not an IAM authorization test). Resource ``*`` with ``aws:RequestedRegion``, as for EC2: the
    Describe and LookupEvents reads are listed without resource scoping in this synthetic stage."""
    actions = sorted({p for perms in manifest.operation_permissions.values() for p in perms})
    return {"Version": "2012-10-17",
            "Statement": [{"Sid": "CloudAutopsyReadOnlyStage2Inventory", "Effect": "Allow", "Action": actions,
                           "Resource": "*",
                           "Condition": {"StringEquals": {"aws:RequestedRegion": "${binding_region}"}}}]}
