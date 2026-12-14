"""Typed platform errors with stable reason codes (CA-MS-03, provisional).

As in ``contracts.errors``, callers and tests branch on ``code``, never on the message, and messages
never echo input content: only fixed text, field names defined by the contract, and numeric limits.
The platform codes are a separate set; the historical contract error codes are unchanged.
"""

# Resource identity (ca-resource-identity/0.1).
IDENTITY_MALFORMED = "identity_malformed"
IDENTITY_ENCODING_INVALID = "identity_encoding_invalid"
IDENTITY_TEXT_INVALID = "identity_text_invalid"
IDENTITY_TOO_LONG = "identity_too_long"
IDENTITY_PROVIDER_MISMATCH = "identity_provider_mismatch"
IDENTITY_SCOPE_VIOLATION = "identity_scope_violation"
IDENTITY_GENERATION_INVALID = "identity_generation_invalid"
TENANT_INVALID = "tenant_invalid"
BINDING_INVALID = "binding_invalid"

# Resource type registry (ca-resource-registry/0.1).
REGISTRY_VERSION_UNSUPPORTED = "registry_version_unsupported"
REGISTRY_MALFORMED = "registry_malformed"
REGISTRY_AMBIGUOUS = "registry_ambiguous"
RESOURCE_TYPE_UNKNOWN = "resource_type_unknown"
NATIVE_OBJECT_INVALID = "native_object_invalid"

# Adapter protocol (ca-adapter-protocol/0.1).
PROTOCOL_VERSION_MISMATCH = "protocol_version_mismatch"
MANIFEST_INVALID = "manifest_invalid"
MANIFEST_DIGEST_MISMATCH = "manifest_digest_mismatch"
REGISTRY_BINDING_MISMATCH = "registry_binding_mismatch"
JOB_INVALID = "job_invalid"
JOB_NOT_AUTHORIZED = "job_not_authorized"
RESULT_INVALID = "result_invalid"
RESULT_JOB_MISMATCH = "result_job_mismatch"
RESULT_OUT_OF_SCOPE = "result_out_of_scope"
RESULT_LIMIT_EXCEEDED = "result_limit_exceeded"

# Adapter protocol 0.2 (CA-MS-05, additive): changes, relationships and native field allowlists.
RESULT_FIELD_NOT_ALLOWED = "result_field_not_allowed"
CHANGE_REJECTED = "change_rejected"
RELATIONSHIP_REJECTED = "relationship_rejected"
CLUSTER_SCOPE_NOT_GRANTED = "cluster_scope_not_granted"

IDENTITY_CODES = frozenset({IDENTITY_MALFORMED, IDENTITY_ENCODING_INVALID, IDENTITY_TEXT_INVALID, IDENTITY_TOO_LONG,
                            IDENTITY_PROVIDER_MISMATCH, IDENTITY_SCOPE_VIOLATION, IDENTITY_GENERATION_INVALID,
                            TENANT_INVALID, BINDING_INVALID})
REGISTRY_CODES = frozenset({REGISTRY_VERSION_UNSUPPORTED, REGISTRY_MALFORMED, REGISTRY_AMBIGUOUS,
                            RESOURCE_TYPE_UNKNOWN, NATIVE_OBJECT_INVALID})
PROTOCOL_CODES = frozenset({PROTOCOL_VERSION_MISMATCH, MANIFEST_INVALID, MANIFEST_DIGEST_MISMATCH,
                            REGISTRY_BINDING_MISMATCH, JOB_INVALID, JOB_NOT_AUTHORIZED, RESULT_INVALID,
                            RESULT_JOB_MISMATCH, RESULT_OUT_OF_SCOPE, RESULT_LIMIT_EXCEEDED,
                            RESULT_FIELD_NOT_ALLOWED, CHANGE_REJECTED, RELATIONSHIP_REJECTED,
                            CLUSTER_SCOPE_NOT_GRANTED})
ALL_CODES = IDENTITY_CODES | REGISTRY_CODES | PROTOCOL_CODES


class PlatformError(ValueError):
    """Base class for every platform contract rejection. ``code`` is one of ``ALL_CODES``."""

    def __init__(self, code, detail=""):
        if code not in ALL_CODES:
            raise AssertionError(f"unregistered platform error code {code!r}")
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}" if detail else code)


class IdentityError(PlatformError):
    """Rejected resource identifier, binding, tenant or identity extraction."""


class RegistryError(PlatformError):
    """Rejected registry document, unknown type or invalid native object."""


class ProtocolError(PlatformError):
    """Rejected adapter manifest, job request or acquisition result."""
