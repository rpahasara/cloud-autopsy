"""Credential broker contract and synthetic test double (CA-MS-06 Tier 1 synthetic stage, CA-FEAT-ING-002).

Provisional, unreviewed. **No credential exists here.** This module fixes the internal contract the future
broker must keep (CA-PAD-009) and a deterministic double that enforces it on synthetic inputs:

* a credential is requested **per job and per adapter**: tenant, binding, job, adapter and manifest digest
  must all agree with the trusted binding and the authorized job;
* the requested actions are exactly the manifest's permissions for the job's operations; any write or
  secret-returning action (``aws_adapter.specs.FORBIDDEN_ACTIONS``) or any action that is not a
  ``Describe*``/``Lookup*`` read is refused;
* AWS: the target is a cross-account IAM role **in the binding's own account**, assumed with an **external ID**
  that the broker holds as an opaque reference (``external_id_ref``), never as a value in a job, result,
  manifest, evidence or diagnostic;
* **exact permissions** (hardened in Stage 1 review): every job operation must be in the adapter's approved
  catalogue (``specs.READ_OPERATIONS``) and the manifest must grant exactly that operation's one approved
  action (``specs.permission``); a broad ``Describe*``/``Lookup*`` name is not enough, and a substituted or
  extra action is refused (``broker_permission_mismatch``). The manifest must be the approved one (pinned
  digest), and the job's adapter version must be the manifest's;
* the job's scope must be the binding's account and region; the reference records tenant, binding, account,
  region, job, adapter, adapter version, manifest digest, operations and actions, and resolves only for a job
  and manifest that match all of them;
* **two lifetimes**: the STS session that a live broker would request (``session_seconds``, within the
  AssumeRole range ``MIN_TTL_S``..``MAX_TTL_S``, so never below 15 minutes) and the shorter **job
  authorization** (``authorized_until_ms``: the job's runtime plus ``JOB_GRACE_MS``, never beyond the
  session). A reference resolves only within the job authorization; the remaining STS session time is not
  authorization, which is why the live design must also revoke at job end (see the CA-MS-06 record);
* every issuance is a distinct reference; issuing again for the same job revokes the job's earlier
  references (one live reference per job, e.g. after a lease-expiry redelivery);
* what is issued is an opaque **reference** (``credref:synthetic:<hex>``): it carries no key, token or
  password, and its ``repr`` shows only the reference.

``LiveBroker.issue`` always refuses with ``broker_live_exchange_unavailable``: live STS ``AssumeRole`` and any
credential exchange are not implemented and not authorized in this stage. No long-lived access key is ever
accepted (there is no field for one). Nothing here proves a real IAM authorization.
"""

import hashlib
import math
import re
from dataclasses import dataclass, field

from ..core import identity as I
from ..core import protocol_v2 as P2
from ..worker.adapters.aws_adapter import specs as S
from . import aws_profile as AP

CONTRACT = "ca-credential-broker/0.1-synthetic"
MIN_TTL_S = 900    # STS AssumeRole minimum session duration
MAX_TTL_S = 3600   # PROVISIONAL ceiling for one acquisition job
JOB_GRACE_MS = 30_000  # PROVISIONAL: authorization beyond the job runtime (result hand-off)
ROLE_ARN = re.compile(r"arn:aws:iam::([0-9]{12}):role/[A-Za-z0-9+=,.@_/-]{1,512}", re.ASCII)
SECRET_REF = re.compile(r"secretref:[a-z0-9-]{1,64}", re.ASCII)
READ_ACTION = re.compile(r"(?:ec2|cloudtrail):(?:Describe|Lookup)[A-Za-z]{1,64}", re.ASCII)
REFERENCE = re.compile(r"credref:synthetic:[0-9a-f]{32}", re.ASCII)


class BrokerError(Exception):
    """``code`` is a fixed identifier safe to log; no credential, reference or external ID is in the message."""

    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class AwsRoleTarget:
    """Trusted configuration per binding: the customer's read role and a reference to its external ID."""
    role_arn: str
    external_id_ref: str

    def __post_init__(self):
        if not isinstance(self.role_arn, str) or not ROLE_ARN.fullmatch(self.role_arn):
            raise BrokerError("broker_target_invalid")
        if not isinstance(self.external_id_ref, str) or not SECRET_REF.fullmatch(self.external_id_ref):
            raise BrokerError("broker_target_invalid")

    @property
    def account(self):
        return ROLE_ARN.fullmatch(self.role_arn).group(1)


@dataclass(frozen=True)
class CredentialReference:
    reference: str
    tenant_id: str
    binding_id: str
    account: str
    region: str
    job_id: str
    adapter_id: str
    adapter_version: str
    manifest_digest: str
    operations: tuple
    actions: tuple
    session_seconds: int
    authorized_until_ms: int
    contract: str = CONTRACT
    _secret_material: None = field(default=None, repr=False)  # always None: references hold no secret

    @property
    def expires_at_ms(self):
        return self.authorized_until_ms

    def __repr__(self):
        return f"CredentialReference({self.reference}, expires_at_ms={self.authorized_until_ms})"


def job_actions(manifest, job):
    """The exact permissions an authorized job needs: the manifest's permissions for the job's operations."""
    return tuple(sorted({p for op in job.operations for p in manifest.operation_permissions[op]}))


def ttl_for(job):
    """STS session duration a live broker would request (AssumeRole minimum 900 s)."""
    return max(MIN_TTL_S, min(MAX_TTL_S, math.ceil(job.limits["max_runtime_ms"] / 1000) + 60))


def authorization_ms(job):
    """Job authorization lifetime: the job's runtime plus a grace, never beyond the STS session."""
    return min(job.limits["max_runtime_ms"] + JOB_GRACE_MS, ttl_for(job) * 1000)


def _check(binding, job, manifest, target):
    if not isinstance(binding, I.Binding) or not isinstance(job, P2.Job) or not isinstance(manifest, P2.Manifest):
        raise BrokerError("broker_request_invalid")
    if binding.provider != "aws" or manifest.provider != "aws":
        raise BrokerError("broker_provider_unsupported")
    if (job.tenant_id, job.binding_id) != (binding.tenant_id, binding.binding_id):
        raise BrokerError("broker_binding_mismatch")
    if len(binding.scope) != 2 or list(job.document.get("scope", ())) != list(binding.scope):
        raise BrokerError("broker_scope_mismatch")
    if manifest.digest != AP.APPROVED_MANIFEST_DIGEST:
        raise BrokerError("broker_manifest_unapproved")
    if job.manifest_digest != manifest.digest or job.document["adapter_id"] != manifest.adapter_id or \
            job.document["adapter_version"] != manifest.adapter_version:
        raise BrokerError("broker_manifest_mismatch")
    if not isinstance(target, AwsRoleTarget):
        raise BrokerError("broker_target_missing")
    if target.account != binding.scope[0]:
        raise BrokerError("broker_account_mismatch")
    for op in job.operations:
        granted = manifest.operation_permissions.get(op)
        if granted is not None and any(p in S.FORBIDDEN_ACTIONS or not isinstance(p, str) or
                                       not READ_ACTION.fullmatch(p) for p in granted):
            raise BrokerError("broker_action_forbidden")
        if op not in S.READ_OPERATIONS or granted is None or list(granted) != [S.permission(op)]:
            raise BrokerError("broker_permission_mismatch")
    return job_actions(manifest, job)


class SyntheticBroker:
    """Deterministic test double of the broker contract. Issues references only; holds no credential."""

    def __init__(self, clock, targets):
        self._clock = clock          # milliseconds
        self._targets = dict(targets)  # binding_id -> AwsRoleTarget (trusted configuration)
        self._issued = {}
        self._revoked = set()
        self._serial = 0

    def issue(self, binding, job, manifest):
        actions = _check(binding, job, manifest, self._targets.get(getattr(binding, "binding_id", None)))
        for known in self._issued.values():
            if (known.tenant_id, known.binding_id, known.job_id) == (binding.tenant_id, binding.binding_id,
                                                                     job.job_id):
                self._revoked.add(known.reference)  # one live reference per job
        self._serial += 1
        seed = "\x1f".join((CONTRACT, str(self._serial), binding.tenant_id, binding.binding_id, job.job_id,
                            manifest.adapter_id, manifest.digest, *actions)).encode("utf-8")
        now = self._clock()
        ref = CredentialReference("credref:synthetic:" + hashlib.sha256(seed).hexdigest()[:32], binding.tenant_id,
                                  binding.binding_id, binding.scope[0], binding.scope[1], job.job_id,
                                  manifest.adapter_id, manifest.adapter_version, manifest.digest,
                                  tuple(sorted(job.operations)), actions, ttl_for(job), now + authorization_ms(job))
        self._issued[ref.reference] = ref
        return ref

    def resolve(self, reference, job, manifest):
        """Check that ``reference`` may be used for ``job`` under ``manifest`` now. Returns the reference; never
        any secret."""
        if not isinstance(reference, str) or not REFERENCE.fullmatch(reference):
            raise BrokerError("broker_reference_invalid")
        ref = self._issued.get(reference)
        if ref is None or reference in self._revoked:
            raise BrokerError("broker_reference_unknown")
        if not isinstance(job, P2.Job) or not isinstance(manifest, P2.Manifest):
            raise BrokerError("broker_request_invalid")
        scope = job.document.get("scope")
        if (ref.tenant_id, ref.binding_id, ref.job_id, ref.adapter_id, ref.adapter_version, ref.manifest_digest,
                [ref.account, ref.region], ref.operations) != \
                (job.tenant_id, job.binding_id, job.job_id, job.document["adapter_id"],
                 job.document["adapter_version"], job.manifest_digest, scope, tuple(sorted(job.operations))):
            raise BrokerError("broker_reference_scope_mismatch")
        if manifest.digest != ref.manifest_digest or job_actions(manifest, job) != ref.actions:
            raise BrokerError("broker_reference_scope_mismatch")
        if self._clock() >= ref.authorized_until_ms:
            raise BrokerError("broker_reference_expired")
        return ref

    def revoke(self, reference):
        self._revoked.add(reference)


class LiveBroker:
    """Placeholder for the live broker. Live STS AssumeRole is not implemented in this stage."""

    def issue(self, binding, job, manifest):
        raise BrokerError("broker_live_exchange_unavailable")
