"""Trusted AWS S3 profile for protocol 0.5 results (CA-MS-06 Stage 3B-2). Synthetic; provisional.

Trusted configuration for the adapter ``aws-s3`` 0.1.0 and its one type ``aws.s3.bucket``. The host applies it whatever
the adapter reports:

* **Session** (``admits_session``): the account and the partition that the issuer observed from the session it issued
  must be those of the trusted binding, exactly and with nothing beside them. The ledger asks before the adapter
  starts. In synthetic work these are fixture values and prove nothing about real credentials.
* **Identity** (``host_identity``): a bucket belongs to partition and account, the first scope segment. The region is
  not part of its identity, and the host assigns a new generation to every acquisition.
* **Projection** (``conforms``, ``admits_resource``): exactly ``Name`` and ``BucketRegion``, a supported name that does
  not contradict the binding, and the bound region.
* **Coverage** (``admits_coverage``): an inventory is ``complete`` or ``partial`` after a full scan. The host requires a
  gap for ``partial``. It is never sampled or unknown.
* **Nothing else**: no relationship, change, event, canonical target, health reading or statement about continuity.
  Changes, events and canonical targets are refused by the defaults of the interface.

The host cannot tell an invented or omitted bucket from a real one: ``coverage_verified`` stays false.

It validates one manifest and one registry, both pinned here (``trusted_configuration``). Not used by the worker, the
scheduler, an agent, the credential broker or the runtime.
"""

import os

from ..contracts import canonical
from ..core import protocol_v5 as P5
from ..core import registry_v3 as R3
from ..worker.adapters.aws_adapter import specs_s3 as S3
from . import aws_profile as AP

REGISTRY_FILE = os.path.join(AP.VECTORS, "ca-resource-registry-0.3-aws-s3.json")
MANIFEST_FILE = os.path.join(AP.VECTORS, "aws-s3-adapter-manifest-0.5.json")
APPROVED_REGISTRY_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "52070392045b31b8ee4e080d8634e68bc5d0bf251b66dad73518f37e6aac1431")
APPROVED_MANIFEST_DIGEST = ("ca-jcs-profile-sha256/0.1-provisional:"
                            "7803a67fb67ff214f2c1cf74b8ab3fd3986b0c24a79ee8b9ebe332c66db07fd4")
TRUSTED_CONFIGURATION = ("aws-s3", "0.1.0", APPROVED_MANIFEST_DIGEST, APPROVED_REGISTRY_DIGEST)
OWNER_SEGMENTS = 1  # of the binding scope (account, region): the account


class AwsS3Profile(P5.ProviderProfileV5):
    provider = "aws"
    protocols = (P5.PROTOCOL_VERSION,)

    def __init__(self, scope=None):
        self._scope = scope

    def for_binding(self, binding):
        scope = S3.scope_of(binding.partition, binding.scope) if binding.provider == self.provider else None
        if scope is None:
            raise ValueError("not an AWS binding of one account and one region in the partition aws")
        return type(self)(scope)

    def bound_scope(self):
        return None if self._scope is None else (self._scope.account, self._scope.region)

    def bound_partition(self):
        return None if self._scope is None else self._scope.partition

    def trusted_configuration(self):
        return TRUSTED_CONFIGURATION

    def host_identity(self, type_key):
        return (OWNER_SEGMENTS, R3.GENERATION_RULE) if type_key == S3.BUCKET else None

    def admits_session(self, binding, session):
        # The bound account is a checked 12-digit account, so an equal value is one too.
        return self._scope is not None and \
            dict(session) == {"account": self._scope.account, "partition": self._scope.partition} and \
            (binding.partition, tuple(binding.scope)) == (self.bound_partition(), self.bound_scope())

    def conforms(self, type_key, native):
        return self._scope is not None and S3.conforms(type_key, native, self._scope)

    def admits_resource(self, type_key, operation, native):
        return S3.is_inventory(type_key, operation, native)

    def admits_coverage(self, type_key, capability, outcome, basis, mode):
        """A listing was read to its end, or it gives no coverage. Anything else is unsupported, never an estimate."""
        return (outcome, basis) in ((("complete", "full_scan"), ("partial", "full_scan")) if capability == "inventory"
                                    else (("unsupported", "none"),))

    def derive(self, objects):
        return []


PROFILE = AwsS3Profile()


def load_registry(expected_digest=APPROVED_REGISTRY_DIGEST):
    with open(REGISTRY_FILE, "rb") as fh:
        registry = R3.load(fh.read())
    if registry.document_digest != expected_digest:
        raise ValueError("the AWS S3 registry differs from the approved digest")
    return registry


def load_manifest(registry, expected_digest=APPROVED_MANIFEST_DIGEST):
    """Decode the S3 manifest, pinned by the digest of the complete document (0.5 has no older form of it)."""
    with open(MANIFEST_FILE, "rb") as fh:
        doc = canonical.loads(fh.read())
    manifest = P5.decode_manifest(doc, registry)
    if manifest.digest != expected_digest:
        raise ValueError("the AWS S3 adapter manifest differs from the approved digest")
    return manifest
