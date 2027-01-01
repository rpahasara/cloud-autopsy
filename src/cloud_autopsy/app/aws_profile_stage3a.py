"""Trusted AWS Stage 3A profile (EBS volumes) for protocol 0.4 results (CA-MS-06). Synthetic; provisional.

The B-1 profile (``aws_profile_v4``) for the eight earlier types, unchanged, plus ``aws.ec2.volume``. Everything here is
trusted configuration, checked again by the host whatever the adapter reports:

* **Projection and scope** (``conforms``): only the reviewed volume fields; ``OwnerId`` must be the bound account,
  ``VolumeArn`` the bound partition, region and account and the projection's own ``VolumeId``, and the zone a
  standard zone of the bound region.
* **Ownership evidence** (``admits_resource``): a volume without any observed ownership field is refused. The host
  never fills one in; it cannot tell a fabricated, well-formed owner from an observed one.
* **Relationships**: ``derive`` is ``relationships_stage3a.derive``; ``relationships_observed`` refuses a complete claim
  over a missing attachment list, a withheld entry or contradictory states (``specs_stage3a.attachments_observed``).
  Structural only; ``coverage_verified`` stays false.
* **Zones across resources** (``relationships_consistent``): a volume and an instance that one of its attachments names
  must be in one Availability Zone. ``derive`` gives no edge for a contradicted pair, so the host refuses one, and a
  complete claim is refused. An instance that is not in the result contradicts nothing.
* **Health and changes** of a volume: declared without operations, so the 0.4 host admits ``unsupported`` only. No
  volume call is in the event table and no change may name a volume, so none can be claimed, from any event.
* A volume is never a relationship target: ``car_target_native`` refuses it.

It validates one manifest (adapter version ``0.4.0``) and registry, both pinned here (``trusted_configuration``); the
B-1 configuration is refused, and the B-1 profile refuses this one. Not used by the worker, the
scheduler, an agent or the runtime.
"""

import os

from ..contracts import canonical
from ..core import protocol_v4 as P4
from ..core import registry as R
from ..worker.adapters.aws_adapter import relationships_stage2 as RL2
from ..worker.adapters.aws_adapter import relationships_stage3a as RL3
from ..worker.adapters.aws_adapter import specs_stage3a as S3
from . import aws_profile as AP
from . import aws_profile_v4 as AP4

REGISTRY_FILE = os.path.join(AP.VECTORS, "ca-resource-registry-0.2-aws-stage3a.json")
MANIFEST_FILE = os.path.join(AP.VECTORS, "aws-ec2-adapter-manifest-0.4-stage3a.json")
APPROVED_REGISTRY_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "ff6061b510812cf2905b3ff7efb1c0c27609ef8b0163589ab898c352ea507acc")
APPROVED_MANIFEST_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "b430f25dc5698e0406440e5dd20e48f86e7b6220dc2bc2fc3727c46279d4d000")
APPROVED_MANIFEST_BASE_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                                 "c98aecfa0cbbc514407ce5ed015c446362fcbe1c612114f272005591850a0124")
TRUSTED_CONFIGURATION = ("aws-ec2", "0.4.0", APPROVED_MANIFEST_DIGEST, APPROVED_REGISTRY_DIGEST)


class AwsProfileStage3A(AP4.AwsProfileV4):
    provider = "aws"
    protocols = (P4.PROTOCOL_VERSION,)

    def conforms(self, type_key, native):
        if type_key != S3.VOLUME:
            return super().conforms(type_key, native)
        return S3.conforms(type_key, native) and (self._scope is None or S3.in_scope(native, self._scope))

    def derive(self, objects):
        if self._scope is None:  # unbound: refused by the host before derivation; no canonical or volume edges
            return RL2.derive(objects)
        return RL3.derive(objects, self._scope)

    def admits_resource(self, type_key, operation, native):
        if type_key != S3.VOLUME:
            return super().admits_resource(type_key, operation, native)
        return S3.is_inventory(type_key, operation, native)

    def admits_change(self, type_key, operation, native):
        return type_key != S3.VOLUME and super().admits_change(type_key, operation, native)

    def relationships_observed(self, type_key, native):
        if type_key != S3.VOLUME:
            return super().relationships_observed(type_key, native)
        return S3.attachments_observed(native)

    def relationships_consistent(self, type_key, objects):
        return type_key != S3.VOLUME or not S3.zone_conflicts(objects)

    def trusted_configuration(self):
        return TRUSTED_CONFIGURATION


PROFILE = AwsProfileStage3A()


def load_registry(expected_digest=APPROVED_REGISTRY_DIGEST):
    with open(REGISTRY_FILE, "rb") as fh:
        registry = R.load(fh.read())
    if registry.digest != expected_digest:
        raise ValueError("the AWS Stage 3A registry differs from the approved digest")
    return registry


def load_manifest(registry, expected_digest=APPROVED_MANIFEST_DIGEST):
    """Decode the Stage 3A manifest, pinned by digest (and its 0.2 view by its own digest)."""
    with open(MANIFEST_FILE, "rb") as fh:
        doc = canonical.loads(fh.read())
    manifest = P4.decode_manifest(doc, registry)
    if manifest.digest != expected_digest or manifest.base.digest != APPROVED_MANIFEST_BASE_DIGEST:
        raise ValueError("the AWS Stage 3A adapter manifest differs from the approved digest")
    return manifest
