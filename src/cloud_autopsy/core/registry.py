"""Resource type registry ``ca-resource-registry/0.1`` (CA-MS-03, URM-002). Provisional, unreviewed.

A registry document is reviewed configuration::

    {"contract_version": "ca-resource-registry/0.1", "registry_id": "...", "types": [entry, ...]}

Each entry has exactly these fields:

``type``                  registry key, ``<provider>.<segment>[.<segment>...]`` (identity ``TYPE_KEY``)
``provider``              the key's first segment
``native_type``           the provider's own type name
``category``              one of ``CATEGORIES``
``identity``              ``{"native_id", "kind", "case", "sub_scope", "generation"}``: dotted paths into the
                          native object and the rules of ``identity.make_identity``
``native_schema``         a reference to the provider schema the paths are written against
``normalized_attributes`` ``[{"name", "path", "type"}]`` with ``type`` in string, integer, boolean
``sensitive_fields``      ``[{"path", "handling"}]`` with ``handling`` ``drop`` or ``digest``
``relationships``         ``[{"name", "target", "cardinality"}]``; every target must be a registered type
``capabilities``          ``{"declared": [...]}`` from ``CAPABILITIES``
``acquisition``           read-operation IDs ``<provider>.<operation>`` an adapter may use for this type

A capability in the registry is only *declared*. Whether it is *verified* for a provider is earned in
the provider coverage matrix (docs/product/PROVIDER-COVERAGE.md), never asserted here: any key other
than ``declared`` under ``capabilities`` is rejected. A registered type is not an implemented provider.

Rejected: any other contract version, unknown or missing fields, malformed values, duplicate types,
types that differ only by letter case, two types for the same provider native type (compared without
case), unknown relationship targets, and attribute paths that overlap a sensitive path.

``digest`` sensitive handling writes ``ca-sensitive-sha256/0.1:<hex>`` of the canonical value. It is an
unsalted digest: a low-entropy value can be recovered by guessing, so ``drop`` is the default choice and
``digest`` is listed for CA-MS-04 review (S-03-08).

``ca-resource-registry/0.2`` (CA-MS-04 P5, ID-02, AT-15) has the same shape and rules except that ``digest``
handling is refused: sensitive fields are dropped. A keyed digest would need an approved requirement and a key
lifecycle, neither of which exists. Version 0.1 documents are still accepted unchanged (historical contracts).
"""

import hashlib
import re
from dataclasses import dataclass

from ..contracts import canonical
from ..contracts.errors import ContractError
from . import errors as E
from . import identity as I
from .errors import IdentityError, RegistryError

REGISTRY_VERSION = "ca-resource-registry/0.1"
REGISTRY_VERSION_V2 = "ca-resource-registry/0.2"
SUPPORTED_VERSIONS = (REGISTRY_VERSION, REGISTRY_VERSION_V2)
SENSITIVE_DIGEST = "ca-sensitive-sha256/0.1"
CATEGORIES = ("cluster", "compute", "configuration", "container", "database", "identity", "messaging",
              "network", "observability", "other", "storage", "workload")
CAPABILITIES = ("change_events", "configuration_history", "inventory", "logs", "metrics")
ATTRIBUTE_TYPES = ("boolean", "integer", "string")
MAX_TYPES = 512          # PROVISIONAL
MAX_LIST = 64            # PROVISIONAL: attributes, sensitive fields, relationships per entry
MAX_OPERATIONS = 32      # PROVISIONAL

IDENT = re.compile(r"[a-z0-9][a-z0-9._-]{0,63}", re.ASCII)
NAME = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
NATIVE_TYPE = re.compile(r"[A-Za-z0-9][A-Za-z0-9./_:-]{0,127}", re.ASCII)
SCHEMA_REF = re.compile(r"[a-z][a-z0-9]{1,15}:[A-Za-z0-9][A-Za-z0-9./_:#-]{0,191}", re.ASCII)
PATH = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}(?:\.[A-Za-z_][A-Za-z0-9_]{0,63}){0,7}", re.ASCII)
OPERATION = re.compile(r"[a-z][a-z0-9]{1,15}\.[a-z][a-z0-9_]{0,63}", re.ASCII)

_TOP = ("contract_version", "registry_id", "types")
_ENTRY = ("type", "provider", "native_type", "category", "identity", "native_schema", "normalized_attributes",
          "sensitive_fields", "relationships", "capabilities", "acquisition")
_IDENTITY = ("native_id", "kind", "case", "sub_scope", "generation")


def _bad(detail):
    return RegistryError(E.REGISTRY_MALFORMED, detail)


def _exact(obj, fields, what):
    if not isinstance(obj, dict):
        raise _bad(f"{what} must be an object")
    if set(obj) != set(fields):
        raise _bad(f"{what} must have exactly: {', '.join(fields)}")


def _match(value, pattern, what):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise _bad(f"{what} is malformed")
    return value


def _list(value, what, maximum, minimum=0):
    if not isinstance(value, list) or not minimum <= len(value) <= maximum:
        raise _bad(f"{what} must be an array of {minimum}..{maximum} items")
    return value


def _overlaps(a, b):
    return a == b or a.startswith(b + ".") or b.startswith(a + ".")


@dataclass(frozen=True)
class TypeEntry:
    type_key: str
    provider: str
    native_type: str
    category: str
    native_id_path: str
    name_based: bool
    case_insensitive: bool
    sub_scope_path: object
    generation_path: object
    native_schema: str
    attributes: tuple       # ((name, path, type), ...)
    sensitive: tuple        # ((path, handling), ...)
    relationships: tuple    # ((name, target, cardinality), ...)
    declared_capabilities: tuple
    operations: tuple


def _entry(doc, version=REGISTRY_VERSION):
    _exact(doc, _ENTRY, "type entry")
    type_key = _match(doc["type"], I.TYPE_KEY, "type")
    provider = _match(doc["provider"], I.PROVIDER, "provider")
    if type_key.split(".", 1)[0] != provider:
        raise _bad("type key must start with its provider")
    native_type = _match(doc["native_type"], NATIVE_TYPE, "native_type")
    if doc["category"] not in CATEGORIES:
        raise _bad("category is not one of the registry categories")
    ident = doc["identity"]
    _exact(ident, _IDENTITY, "identity")
    native_id_path = _match(ident["native_id"], PATH, "identity.native_id")
    if ident["kind"] not in ("immutable", "name"):
        raise _bad("identity.kind must be immutable or name")
    if ident["case"] not in ("sensitive", "insensitive"):
        raise _bad("identity.case must be sensitive or insensitive")
    sub_scope = ident["sub_scope"]
    if sub_scope is not None:
        _match(sub_scope, PATH, "identity.sub_scope")
    generation = ident["generation"]
    if ident["kind"] == "name":
        _match(generation, PATH, "identity.generation")
    elif generation is not None:
        raise _bad("identity.generation is only for name-based types")
    schema = _match(doc["native_schema"], SCHEMA_REF, "native_schema")
    if schema.split(":", 1)[0] != provider:
        raise _bad("native_schema must reference the provider")

    sensitive = []
    for item in _list(doc["sensitive_fields"], "sensitive_fields", MAX_LIST):
        _exact(item, ("path", "handling"), "sensitive field")
        path = _match(item["path"], PATH, "sensitive field path")
        if item["handling"] not in ("drop", "digest"):
            raise _bad("sensitive field handling must be drop or digest")
        if item["handling"] == "digest" and version != REGISTRY_VERSION:
            raise _bad("registry 0.2 refuses digest handling: no approved requirement or key lifecycle (S-03-08)")
        sensitive.append((path, item["handling"]))
    if len({p for p, _ in sensitive}) != len(sensitive):
        raise _bad("duplicate sensitive field path")
    identity_paths = [p for p in (native_id_path, sub_scope, generation) if p is not None]
    for path, _ in sensitive:
        if any(_overlaps(path, ip) for ip in identity_paths):
            raise _bad("an identity path may not be sensitive")

    attributes = []
    for item in _list(doc["normalized_attributes"], "normalized_attributes", MAX_LIST):
        _exact(item, ("name", "path", "type"), "normalized attribute")
        name = _match(item["name"], NAME, "attribute name")
        path = _match(item["path"], PATH, "attribute path")
        if item["type"] not in ATTRIBUTE_TYPES:
            raise _bad("attribute type must be string, integer or boolean")
        if any(_overlaps(path, sp) for sp, _ in sensitive):
            raise _bad("a normalized attribute may not read a sensitive path")
        attributes.append((name, path, item["type"]))
    if len({a[0] for a in attributes}) != len(attributes):
        raise _bad("duplicate normalized attribute name")

    relationships = []
    for item in _list(doc["relationships"], "relationships", MAX_LIST):
        _exact(item, ("name", "target", "cardinality"), "relationship")
        name = _match(item["name"], NAME, "relationship name")
        target = _match(item["target"], I.TYPE_KEY, "relationship target")
        if item["cardinality"] not in ("one", "many"):
            raise _bad("relationship cardinality must be one or many")
        relationships.append((name, target, item["cardinality"]))
    if len({r[0] for r in relationships}) != len(relationships):
        raise _bad("duplicate relationship name")

    caps = doc["capabilities"]
    if not isinstance(caps, dict) or set(caps) != {"declared"}:
        raise _bad("capabilities must be exactly {\"declared\": [...]}; verification is earned in the coverage matrix")
    declared = _list(caps["declared"], "capabilities.declared", len(CAPABILITIES))
    if any(c not in CAPABILITIES for c in declared) or len(set(declared)) != len(declared):
        raise _bad("declared capabilities must be distinct registry capabilities")

    operations = _list(doc["acquisition"], "acquisition", MAX_OPERATIONS, minimum=1)
    for op in operations:
        _match(op, OPERATION, "acquisition operation")
        if op.split(".", 1)[0] != provider:
            raise _bad("acquisition operations must belong to the provider")
    if len(set(operations)) != len(operations):
        raise _bad("duplicate acquisition operation")

    return TypeEntry(type_key, provider, native_type, doc["category"], native_id_path, ident["kind"] == "name",
                     ident["case"] == "insensitive", sub_scope, generation, schema, tuple(attributes),
                     tuple(sensitive), tuple(relationships), tuple(sorted(declared)), tuple(sorted(operations)))


def _lookup(native, path):
    node = native
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return None
        node = node[part]
    return node


class Registry:
    """A validated, immutable registry. Build with ``load`` (bytes) or ``from_document`` (decoded JSON)."""

    def __init__(self, registry_id, entries, digest):
        self.registry_id = registry_id
        self._entries = entries
        self.digest = digest

    @property
    def types(self):
        return tuple(sorted(self._entries))

    def entry(self, type_key):
        try:
            return self._entries[type_key]
        except (KeyError, TypeError):
            raise RegistryError(E.RESOURCE_TYPE_UNKNOWN, "type is not registered") from None

    def capability_status(self, type_key, capability):
        """``"declared"`` or ``None``. The registry never reports a capability as verified."""
        return "declared" if capability in self.entry(type_key).declared_capabilities else None

    def extract(self, binding, type_key, native):
        """The identity of one native object, with scope from the trusted binding only."""
        entry = self.entry(type_key)
        if not isinstance(native, dict):
            raise RegistryError(E.NATIVE_OBJECT_INVALID, "native object must be a JSON object")
        if binding.provider != entry.provider:
            raise IdentityError(E.IDENTITY_PROVIDER_MISMATCH, "binding provider does not match the type")
        native_id = _scalar_text(_lookup(native, entry.native_id_path), "native_id")
        sub_scope = None
        if entry.sub_scope_path is not None:
            sub_scope = _scalar_text(_lookup(native, entry.sub_scope_path), "sub-scope")
        generation = None
        if entry.name_based:
            generation = _scalar_text(_lookup(native, entry.generation_path), "generation")
        return I.make_identity(binding, type_key, native_id, sub_scope=sub_scope, generation=generation,
                               sub_scoped=entry.sub_scope_path is not None, name_based=entry.name_based,
                               case_insensitive=entry.case_insensitive)

    def normalize(self, type_key, native):
        """Normalized attributes present in ``native``; sensitive paths are never read."""
        entry = self.entry(type_key)
        if not isinstance(native, dict):
            raise RegistryError(E.NATIVE_OBJECT_INVALID, "native object must be a JSON object")
        out = {}
        for name, path, kind in entry.attributes:
            value = _lookup(native, path)
            if value is None:
                continue
            ok = {"string": isinstance(value, str), "boolean": isinstance(value, bool),
                  "integer": isinstance(value, int) and not isinstance(value, bool)}[kind]
            if not ok:
                raise RegistryError(E.NATIVE_OBJECT_INVALID, f"attribute {name} has the wrong type")
            out[name] = value
        return out

    def sanitize(self, type_key, native):
        """A copy of ``native`` with each sensitive path dropped or replaced by its digest."""
        entry = self.entry(type_key)
        if not isinstance(native, dict):
            raise RegistryError(E.NATIVE_OBJECT_INVALID, "native object must be a JSON object")
        copy = _deep_copy(native)
        for path, handling in entry.sensitive:
            parts = path.split(".")
            parent = _lookup(copy, ".".join(parts[:-1])) if len(parts) > 1 else copy
            if isinstance(parent, dict) and parts[-1] in parent:
                if handling == "drop":
                    del parent[parts[-1]]
                else:
                    try:
                        data = canonical.canonical_bytes(parent[parts[-1]])
                    except ContractError:
                        raise RegistryError(E.NATIVE_OBJECT_INVALID, "sensitive value is not canonical JSON") from None
                    parent[parts[-1]] = f"{SENSITIVE_DIGEST}:{hashlib.sha256(data).hexdigest()}"
        return copy


def _scalar_text(value, what):
    if isinstance(value, bool):
        raise RegistryError(E.NATIVE_OBJECT_INVALID, f"{what} must be a string or non-negative integer")
    if isinstance(value, int) and value >= 0:
        return str(value)
    if isinstance(value, str) and value:
        return value
    raise RegistryError(E.NATIVE_OBJECT_INVALID, f"{what} is missing or not a string or non-negative integer")


def _deep_copy(value):
    if isinstance(value, dict):
        return {k: _deep_copy(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_deep_copy(v) for v in value]
    return value


def from_document(doc):
    if not isinstance(doc, dict) or "contract_version" not in doc:
        raise _bad("registry must be an object with contract_version")
    if doc["contract_version"] not in SUPPORTED_VERSIONS:
        raise RegistryError(E.REGISTRY_VERSION_UNSUPPORTED, f"expected one of {', '.join(SUPPORTED_VERSIONS)}")
    _exact(doc, _TOP, "registry")
    registry_id = _match(doc["registry_id"], IDENT, "registry_id")
    entries = {}
    folded = {}
    natives = {}
    for item in _list(doc["types"], "types", MAX_TYPES, minimum=1):
        entry = _entry(item, doc["contract_version"])
        if entry.type_key in entries:
            raise RegistryError(E.REGISTRY_AMBIGUOUS, "duplicate type key")
        if entry.type_key.lower() in folded:
            raise RegistryError(E.REGISTRY_AMBIGUOUS, "type keys differ only by letter case")
        native = (entry.provider, entry.native_type.lower())
        if native in natives:
            raise RegistryError(E.REGISTRY_AMBIGUOUS, "two types claim the same provider native type")
        entries[entry.type_key] = entry
        folded[entry.type_key.lower()] = entry.type_key
        natives[native] = entry.type_key
    for entry in entries.values():
        for _, target, _ in entry.relationships:
            if target not in entries:
                raise _bad("relationship target is not a registered type")
    try:
        digest = canonical.digest(doc)
    except ContractError:
        raise _bad("registry is not canonical JSON") from None
    return Registry(registry_id, entries, digest)


def load(data):
    """Validate registry bytes under the canonical JSON profile and this contract."""
    try:
        doc = canonical.loads(data)
    except ContractError:
        raise _bad("registry is not canonical-profile JSON") from None
    return from_document(doc)
