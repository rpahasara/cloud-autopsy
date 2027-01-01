"""Trusted AWS provider profile for ``ca-adapter-protocol/0.3`` (first increment, ``restricted-1``).

Provisional, unreviewed, synthetic only. Nothing here touches the AWS adapter (still 0.2; migration is WP4),
an AWS account, a credential or the runtime. It defines what the host admits from a 0.3 AWS EC2 result:

* the 0.2 projection, allowlist, binding-region and edge-derivation rules, reused unchanged from
  ``app.aws_profile`` (``AwsProfile.for_binding``);
* CloudTrail ``LookupEvents`` events for the existing EC2 operations only (``RunInstances``,
  ``StartInstances``, ``StopInstances``, ``TerminateInstances``, ``ModifyInstanceAttribute``), outcome
  ``accepted`` or ``failed``, with an empty event ``native`` and a GUID event identifier;
* the reviewed lifecycle table: every accepted call supports ``requested`` only (an accepted termination is
  not termination); a failed call supports no change; ``deleted``/``observed_state`` needs a
  ``DescribeInstances`` observation of the same instance in state ``terminated``;
* coverage: ``event_continuity`` and ``sampled`` never (CloudTrail ``LookupEvents`` can never make
  ``changes`` complete); health is observed only when a status reading exists (the 0.2 projection's
  ``unknown``/``unknown`` placeholder is indistinguishable from an unread status, so it never counts);
* binding: the profile must be bound (``for_binding``) to the same partition and scope as the trusted binding;
* configuration: results of adapter version ``0.1.0`` under its own manifest and registry only
  (``trusted_configuration``), even when another 0.3 version's result holds EC2 types alone or nothing;
* time: occurrence ``aws.cloudtrail.event_time`` only; no recording time; no clock domain is declared, so
  every provider-time comparison is unordered (D-3: no real-provider continuity assumption is approved).
"""

import os
import re

from ..contracts import canonical
from ..core import protocol_v3 as P3
from ..worker.adapters.aws_adapter import specs as S
from . import aws_profile as AP

MANIFEST_FILE = os.path.join(AP.VECTORS, "aws-ec2-adapter-manifest-0.3.json")
APPROVED_MANIFEST_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "cd25e24c18d462838b250b12d076e3f5655d121bf3487cdb4a081511e16e4e69")
TRUSTED_CONFIGURATION = ("aws-ec2", "0.1.0", APPROVED_MANIFEST_DIGEST, AP.APPROVED_REGISTRY_DIGEST)
SOURCE = "aws.cloudtrail"
ID_SCHEME = "aws.cloudtrail.event_id"
EVENT_TIME = "aws.cloudtrail.event_time"
SERVICE = "ec2.amazonaws.com"
EVENT_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII)
DESCRIBE_INSTANCES = S.SPECS[S.INSTANCE].list_operation
# Reviewed lifecycle table (specification section 8.2, as reconciled): accepted calls are requests, never transitions.
CHANGE_SEMANTICS = {
    "RunInstances": frozenset({(S.INSTANCE, "added", "requested")}),
    "StartInstances": frozenset({(S.INSTANCE, "modified", "requested")}),
    "StopInstances": frozenset({(S.INSTANCE, "modified", "requested")}),
    "TerminateInstances": frozenset({(S.INSTANCE, "deleted", "requested")}),
    "ModifyInstanceAttribute": frozenset({(S.INSTANCE, "modified", "requested")}),
}
EVENT_OUTCOMES = ("accepted", "failed")


class AwsProfileV3(P3.ProviderProfileV3):
    provider = "aws"

    def __init__(self, bound=None, scope=None, partition=None):
        self._v2 = bound or AP.PROFILE
        self._scope = scope
        self._partition = partition

    def for_binding(self, binding):
        """The profile the platform uses: region enforcement plus the bound scope and partition (P3-GPT-009).
        An unbound profile is refused by the 0.3 validator."""
        return type(self)(AP.PROFILE.for_binding(binding), tuple(binding.scope), binding.partition)

    def bound_scope(self):
        return self._scope

    def bound_partition(self):
        return self._partition

    def trusted_configuration(self):
        return TRUSTED_CONFIGURATION

    # 0.2 meaning, reused unchanged
    def conforms(self, type_key, native):
        return self._v2.conforms(type_key, native)

    def derive(self, objects):
        return self._v2.derive(objects)

    def admits_resource(self, type_key, operation, native):
        return self._v2.admits_resource(type_key, operation, native)

    def admits_change(self, type_key, operation, native):
        return type_key == S.INSTANCE and operation in (S.EVENT_SOURCE, DESCRIBE_INSTANCES) and \
            isinstance(native, dict) and set(native) == {"InstanceId"}

    # 0.3 additions
    def admits_event(self, source, operation, service, name, outcome):
        return source == SOURCE and operation == S.EVENT_SOURCE and service == SERVICE and \
            name in CHANGE_SEMANTICS and outcome in EVENT_OUTCOMES

    def event_id_pattern(self, id_scheme):
        return EVENT_ID if id_scheme == ID_SCHEME else None

    def records_actors(self, source):
        return source == SOURCE

    def change_semantics(self, source, service, name, outcome):
        if source != SOURCE or service != SERVICE or outcome != "accepted":
            return frozenset()
        return CHANGE_SEMANTICS.get(name, frozenset())

    def state_supports(self, type_key, change, effect, resource_native):
        state = resource_native.get("State") if isinstance(resource_native, dict) else None
        return (type_key, change, effect) == (S.INSTANCE, "deleted", "observed_state") and \
            isinstance(state, dict) and state.get("Name") == "terminated"

    def admits_coverage(self, type_key, capability, outcome, basis, mode):
        return basis not in ("event_continuity", "sampled")

    def health_observed(self, type_key, native):
        checks = native.get("StatusChecks") if isinstance(native, dict) else None
        return type_key == S.INSTANCE and isinstance(checks, dict) and \
            set(checks.values()) != {"unknown"} and len(checks) == 2

    def occurrence_kinds(self, source):
        return (EVENT_TIME,) if source == SOURCE else ()


PROFILE = AwsProfileV3()


def load_manifest(registry, expected_digest=APPROVED_MANIFEST_DIGEST):
    """Decode the reviewed 0.3 AWS manifest (synthetic stage), pinned by digest. Its shared fields equal the
    approved 0.2 manifest's, so its 0.2 view carries the approved 0.2 digest."""
    with open(MANIFEST_FILE, "rb") as fh:
        doc = canonical.loads(fh.read())
    manifest = P3.decode_manifest(doc, registry)
    if manifest.digest != expected_digest or manifest.base.digest != AP.APPROVED_MANIFEST_DIGEST:
        raise ValueError("the AWS 0.3 adapter manifest differs from the approved digest")
    return manifest
