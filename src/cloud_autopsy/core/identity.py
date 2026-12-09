"""Universal resource identity ``ca-resource-identity/0.1`` (CA-MS-03, URM-001). Provisional, unreviewed.

Identifier (docs/product/UNIVERSAL-RESOURCE-MODEL.md section 2)::

    car:<provider>:<partition>:<scope-path>:<type>:<native-id>

Encoding rules (each makes exactly one string per identity, so no two identities share a string and
no string has two readings):

* ``provider`` is ``[a-z][a-z0-9]{1,15}``. ``type`` is a registry type key whose first segment is the
  provider, for example ``k8s.apps.deployment``. Neither is escaped; both are case-sensitive keys.
* ``partition``, every ``scope-path`` segment and ``native-id`` are *components*: Unicode text in
  NFC form with no control (Cc), format (Cf), surrogate (Cs) or line/paragraph separator (Zl, Zp)
  characters, 1..512 characters long, encoded as UTF-8 and percent-encoded. Only the unreserved bytes
  ``A-Z a-z 0-9 - . _ ~`` appear literally; every other byte is ``%XX`` with uppercase hex. Encoding an
  unreserved byte, lowercase hex, invalid UTF-8 and non-NFC text are all rejected when parsing, so
  ``:`` and ``/`` inside a component can never be confused with separators.
* ``scope-path`` is 1..8 components joined by ``/``.
* The whole identifier is at most 4096 bytes. Text is compared exactly (case-sensitive). Where a
  provider treats an identifier as case-insensitive, the registry entry says so and extraction lowers
  it (ASCII only) before encoding, so the identifier itself stays case-sensitive and unambiguous.

Identity (beyond the string):

* ``tenant_id`` (a lowercase UUID) is carried beside the identifier, never inside it. The same ``car:``
  string in two tenants names two unrelated resources; ``key()`` includes the tenant.
* ``generation`` is required for name-based native IDs and forbidden for immutable ones. Re-creation of
  a name-based resource keeps the ``car:`` string and changes the generation, so ``key()`` differs and
  the two resources are never merged.
* Provider, partition and the binding part of the scope come only from a trusted ``Binding``. A native
  payload contributes only the type-declared sub-scope (for example a Kubernetes namespace or an Azure
  resource group), which must be listed by the binding, and the native ID.

Unicode classification uses this interpreter's ``unicodedata`` (recorded as ``UNICODE_VERSION``).
Existing evidence identities (``ca-evidence-id-sha256``) are unchanged and are not derived from this.
"""

import re
import unicodedata
from dataclasses import dataclass

from ..contracts import canonical
from . import errors as E
from .errors import IdentityError

IDENTITY_VERSION = "ca-resource-identity/0.1"
SCHEME = "car"
UNICODE_VERSION = unicodedata.unidata_version
MAX_COMPONENT_CHARS = 512
MAX_SCOPE_SEGMENTS = 8
MAX_IDENTIFIER_BYTES = 4096
MAX_SUB_SCOPES = 256

PROVIDER = re.compile(r"[a-z][a-z0-9]{1,15}", re.ASCII)
TYPE_KEY = re.compile(r"[a-z][a-z0-9]{1,15}(?:\.[a-z][A-Za-z0-9]{0,47}){1,4}", re.ASCII)
TENANT_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.ASCII)
GENERATION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:+-]{0,63}", re.ASCII)
_ENCODED = re.compile(r"(?:[A-Za-z0-9._~-]|%[0-9A-F]{2})+", re.ASCII)
_UNRESERVED = frozenset(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_FORBIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})


def _check_text(text, what):
    if not isinstance(text, str) or not text:
        raise IdentityError(E.IDENTITY_MALFORMED, f"{what} must be a non-empty string")
    if len(text) > MAX_COMPONENT_CHARS:
        raise IdentityError(E.IDENTITY_TOO_LONG, f"{what} exceeds {MAX_COMPONENT_CHARS} characters")
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        raise IdentityError(E.IDENTITY_TEXT_INVALID, f"{what} contains a lone surrogate") from None
    if any(unicodedata.category(ch) in _FORBIDDEN_CATEGORIES for ch in text):
        raise IdentityError(E.IDENTITY_TEXT_INVALID, f"{what} contains a control, format or separator character")
    if not unicodedata.is_normalized("NFC", text):
        raise IdentityError(E.IDENTITY_TEXT_INVALID, f"{what} is not in Unicode NFC form")
    return text


def encode_component(text, what="component"):
    """Percent-encode one validated component."""
    _check_text(text, what)
    return "".join(chr(b) if b in _UNRESERVED else f"%{b:02X}" for b in text.encode("utf-8"))


def decode_component(encoded, what="component"):
    """Decode one component, rejecting every non-canonical spelling."""
    if not isinstance(encoded, str) or not _ENCODED.fullmatch(encoded):
        raise IdentityError(E.IDENTITY_ENCODING_INVALID, f"{what} is not percent-encoded with uppercase hex")
    raw = bytearray()
    i = 0
    while i < len(encoded):
        if encoded[i] == "%":
            byte = int(encoded[i + 1:i + 3], 16)
            if byte in _UNRESERVED:
                raise IdentityError(E.IDENTITY_ENCODING_INVALID, f"{what} encodes an unreserved character")
            raw.append(byte)
            i += 3
        else:
            raw.append(ord(encoded[i]))
            i += 1
    try:
        text = bytes(raw).decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise IdentityError(E.IDENTITY_ENCODING_INVALID, f"{what} is not valid UTF-8") from None
    _check_text(text, what)
    if encode_component(text, what) != encoded:  # defensive: encoding is the exact inverse
        raise IdentityError(E.IDENTITY_ENCODING_INVALID, f"{what} is not canonically encoded")
    return text


def validate_tenant(tenant_id):
    if not isinstance(tenant_id, str) or not TENANT_ID.fullmatch(tenant_id):
        raise IdentityError(E.TENANT_INVALID, "tenant_id must be a lowercase UUID")
    return tenant_id


def _validate_parts(provider, partition, scope, type_key, native_id):
    if not isinstance(provider, str) or not PROVIDER.fullmatch(provider):
        raise IdentityError(E.IDENTITY_MALFORMED, "provider must match [a-z][a-z0-9]{1,15}")
    if not isinstance(type_key, str) or not TYPE_KEY.fullmatch(type_key):
        raise IdentityError(E.IDENTITY_MALFORMED, "type is not a valid registry type key")
    if type_key.split(".", 1)[0] != provider:
        raise IdentityError(E.IDENTITY_PROVIDER_MISMATCH, "type key does not belong to the provider")
    if not isinstance(scope, tuple) or not 1 <= len(scope) <= MAX_SCOPE_SEGMENTS:
        raise IdentityError(E.IDENTITY_MALFORMED, f"scope must have 1..{MAX_SCOPE_SEGMENTS} segments")
    _check_text(partition, "partition")
    for segment in scope:
        _check_text(segment, "scope segment")
    _check_text(native_id, "native_id")


def format_car(provider, partition, scope, type_key, native_id):
    """Return the canonical identifier string for already-validated parts."""
    scope = tuple(scope)
    _validate_parts(provider, partition, scope, type_key, native_id)
    text = ":".join((SCHEME, provider, encode_component(partition, "partition"),
                     "/".join(encode_component(s, "scope segment") for s in scope), type_key,
                     encode_component(native_id, "native_id")))
    if len(text.encode("ascii")) > MAX_IDENTIFIER_BYTES:
        raise IdentityError(E.IDENTITY_TOO_LONG, f"identifier exceeds {MAX_IDENTIFIER_BYTES} bytes")
    return text


def parse_car(text):
    """Parse an identifier string into (provider, partition, scope, type, native_id); strict."""
    if not isinstance(text, str):
        raise IdentityError(E.IDENTITY_MALFORMED, "identifier must be a string")
    if len(text.encode("utf-8", "surrogatepass")) > MAX_IDENTIFIER_BYTES:
        raise IdentityError(E.IDENTITY_TOO_LONG, f"identifier exceeds {MAX_IDENTIFIER_BYTES} bytes")
    fields = text.split(":")
    if len(fields) != 6 or fields[0] != SCHEME:
        raise IdentityError(E.IDENTITY_MALFORMED, "identifier must be car: followed by five fields")
    _, provider, partition, scope_path, type_key, native = fields
    if not PROVIDER.fullmatch(provider):
        raise IdentityError(E.IDENTITY_MALFORMED, "provider must match [a-z][a-z0-9]{1,15}")
    if not TYPE_KEY.fullmatch(type_key):
        raise IdentityError(E.IDENTITY_MALFORMED, "type is not a valid registry type key")
    segments = scope_path.split("/")
    if not 1 <= len(segments) <= MAX_SCOPE_SEGMENTS:
        raise IdentityError(E.IDENTITY_MALFORMED, f"scope must have 1..{MAX_SCOPE_SEGMENTS} segments")
    parts = (provider, decode_component(partition, "partition"),
             tuple(decode_component(s, "scope segment") for s in segments), type_key,
             decode_component(native, "native_id"))
    if format_car(*parts) != text:
        raise IdentityError(E.IDENTITY_MALFORMED, "identifier is not in canonical form")
    return parts


@dataclass(frozen=True)
class Binding:
    """A trusted provider binding: reviewed configuration, never adapter or payload input.

    ``scope`` is the binding-level scope path (for example a cluster UID, an account and region, a
    subscription ID or a project number). ``sub_scopes`` lists the sub-scope values (namespaces,
    resource groups, zones) whose resources this binding may identify; it may be empty.
    """

    tenant_id: str
    binding_id: str
    provider: str
    partition: str
    scope: tuple
    sub_scopes: frozenset = frozenset()

    def __post_init__(self):
        try:
            validate_tenant(self.tenant_id)
            if not isinstance(self.binding_id, str) or not TENANT_ID.fullmatch(self.binding_id):
                raise IdentityError(E.BINDING_INVALID, "binding_id must be a lowercase UUID")
            if not isinstance(self.scope, tuple) or not isinstance(self.sub_scopes, frozenset):
                raise IdentityError(E.BINDING_INVALID, "scope must be a tuple and sub_scopes a frozenset")
            if len(self.scope) >= MAX_SCOPE_SEGMENTS:
                raise IdentityError(E.BINDING_INVALID, "binding scope leaves no room for a sub-scope")
            if len(self.sub_scopes) > MAX_SUB_SCOPES:
                raise IdentityError(E.BINDING_INVALID, f"at most {MAX_SUB_SCOPES} sub-scopes")
            _validate_parts(self.provider, self.partition, self.scope, f"{self.provider}.binding", "x")
            for value in self.sub_scopes:
                _check_text(value, "sub-scope")
        except IdentityError as exc:
            if exc.code == E.TENANT_INVALID:
                raise
            raise IdentityError(E.BINDING_INVALID, exc.detail) from None

    @classmethod
    def from_record(cls, record):
        fields = ("tenant_id", "binding_id", "provider", "partition", "scope", "sub_scopes")
        if not isinstance(record, dict) or set(record) != set(fields):
            raise IdentityError(E.BINDING_INVALID, "binding record must have exactly: " + ", ".join(fields))
        if not isinstance(record["scope"], list) or not isinstance(record["sub_scopes"], list):
            raise IdentityError(E.BINDING_INVALID, "scope and sub_scopes must be arrays")
        if len(set(record["sub_scopes"])) != len(record["sub_scopes"]):
            raise IdentityError(E.BINDING_INVALID, "sub_scopes has duplicate entries")
        return cls(record["tenant_id"], record["binding_id"], record["provider"], record["partition"],
                   tuple(record["scope"]), frozenset(record["sub_scopes"]))

    def to_record(self):
        return {"tenant_id": self.tenant_id, "binding_id": self.binding_id, "provider": self.provider,
                "partition": self.partition, "scope": list(self.scope), "sub_scopes": sorted(self.sub_scopes)}


@dataclass(frozen=True)
class ResourceIdentity:
    tenant_id: str
    binding_id: str
    car: str
    type_key: str
    generation: object = None  # str for name-based types, None for immutable native IDs

    def key(self):
        """The identity key: tenant, identifier and generation. Distinct keys are distinct resources."""
        return (self.tenant_id, self.car, self.generation or "")

    def to_record(self):
        return {"contract_version": IDENTITY_VERSION, "tenant_id": self.tenant_id, "car": self.car,
                "generation": self.generation}

    def digest(self):
        return canonical.digest(self.to_record())


def _fold(text, case_insensitive, what):
    if not case_insensitive:
        return text
    if not isinstance(text, str) or not text.isascii():
        raise IdentityError(E.IDENTITY_TEXT_INVALID, f"case-insensitive {what} must be ASCII")
    return text.lower()


def make_identity(binding, type_key, native_id, *, sub_scope=None, generation=None, sub_scoped=False,
                  name_based=False, case_insensitive=False):
    """Build an identity from a trusted binding and extracted native values (see ``registry.extract``)."""
    if not isinstance(binding, Binding):
        raise IdentityError(E.BINDING_INVALID, "a trusted Binding is required")
    if not isinstance(type_key, str) or not TYPE_KEY.fullmatch(type_key):
        raise IdentityError(E.IDENTITY_MALFORMED, "type is not a valid registry type key")
    if type_key.split(".", 1)[0] != binding.provider:
        raise IdentityError(E.IDENTITY_PROVIDER_MISMATCH, "type key does not belong to the binding's provider")
    native_id = _fold(native_id, case_insensitive, "native_id")
    scope = binding.scope
    if sub_scoped:
        sub_scope = _fold(sub_scope, case_insensitive, "sub-scope")
        _check_text(sub_scope, "sub-scope")
        if sub_scope not in binding.sub_scopes:
            raise IdentityError(E.IDENTITY_SCOPE_VIOLATION, "sub-scope is not authorized by the binding")
        scope = scope + (sub_scope,)
    elif sub_scope is not None:
        raise IdentityError(E.IDENTITY_SCOPE_VIOLATION, "type is not sub-scoped")
    if name_based:
        if not isinstance(generation, str) or not GENERATION.fullmatch(generation):
            raise IdentityError(E.IDENTITY_GENERATION_INVALID, "name-based identity needs a valid generation")
    elif generation is not None:
        raise IdentityError(E.IDENTITY_GENERATION_INVALID, "immutable identity must not carry a generation")
    car = format_car(binding.provider, binding.partition, scope, type_key, native_id)
    return ResourceIdentity(binding.tenant_id, binding.binding_id, car, type_key, generation)
