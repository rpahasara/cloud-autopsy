"""Resource type registry ``ca-resource-registry/0.3``: owner-scoped types with a host-assigned generation.

Provisional; synthetic evidence only; used by ``ca-adapter-protocol/0.5`` and by nothing else. 0.3 is 0.2 with one
change in ``identity``: it has a ``scope``.

* ``"scope": "binding"``: exactly the 0.2 rules, including where ``generation`` comes from.
* ``"scope": "owner"``: the identity is formed in the leading part of the binding scope (its owner), which part is
  decided by the trusted profile. Only for ``"kind": "name"`` without a sub-scope, and only together with
  ``"generation": {"source": "host", "rule": "acquisition-scoped/0.1"}``. Each of the two without the other is refused.

**Owner-scoped types carry no claim over time.** A name can be given up and taken again, and every acquisition has its
own generation. Such a type may declare the capability ``inventory`` only, no relationship, and no other type may
declare a relationship to it.

**Older hosts must not accept a 0.3 registry.** ``RegistryV3`` is not the class of the older loader, and every member
that an older host reads refuses with ``registry_version_unsupported``. The older loader refuses a 0.3 document.

**The compatibility view.** The 0.5 host reuses the shared internal rules, which expect an object shaped like an older
registry. ``RegistryV3._view`` lends one for the length of a ``with`` block, to the thread that opened it. After the
block, also after an exception, every member of the view refuses. An older host given a live view would accept it, so
the 0.5 host never returns, stores or passes one on. The view also replaces identity extraction: for an owner-scoped
type the identity is formed from the trusted binding and the host's generation, never from an adapter value.
"""

import dataclasses
import threading
from contextlib import contextmanager

from ..contracts import canonical
from ..contracts.errors import ContractError
from . import errors as E
from . import identity as I
from . import registry as R
from .errors import IdentityError, RegistryError

REGISTRY_VERSION = "ca-resource-registry/0.3"
GENERATION_RULE = "acquisition-scoped/0.1"
HOST_GENERATION = {"source": "host", "rule": GENERATION_RULE}
SCOPES = ("binding", "owner")
OWNER_CAPABILITIES = ("inventory",)

_IDENTITY = R._IDENTITY + ("scope",)


def _unsupported():
    return RegistryError(E.REGISTRY_VERSION_UNSUPPORTED, "a 0.3 registry is usable only inside the 0.5 host")


class RegistryV3:
    """A validated, immutable 0.3 registry. Build with ``load`` (bytes) or ``from_document`` (decoded JSON)."""

    __slots__ = ("_identifier", "_document_digest", "_entries", "_owner")

    def __init__(self, identifier, document_digest, entries, owner):
        for name, value in (("_identifier", identifier), ("_document_digest", document_digest),
                            ("_entries", dict(entries)), ("_owner", frozenset(owner))):
            object.__setattr__(self, name, value)

    def __setattr__(self, name, value):
        raise AttributeError("a registry is immutable")

    def __delattr__(self, name):
        raise AttributeError("a registry is immutable")

    @property
    def identifier(self):
        return self._identifier

    @property
    def document_digest(self):
        return self._document_digest

    @property
    def type_keys(self):
        return tuple(sorted(self._entries))

    def owner_scoped(self, type_key):
        """True for an owner-scoped type, whose generation is assigned by the host (``GENERATION_RULE``)."""
        if not isinstance(type_key, str) or type_key not in self._entries:
            raise RegistryError(E.RESOURCE_TYPE_UNKNOWN, "type is not registered")
        return type_key in self._owner

    @contextmanager
    def _view(self, owner_rules=None):
        """Lend an older-shaped view to this thread for one block. ``owner_rules`` maps each owner-scoped type whose
        resources may be identified to ``(leading scope segments, generation)``; without it none can be."""
        view = _CompatibilityView(self, dict(owner_rules or {}))
        try:
            yield view
        finally:
            view._close()

    # Every member an older host reads. Nothing here answers, so no older host can decode, authorize or validate.
    def _refuse(self, *_args, **_kwargs):
        raise _unsupported()

    registry_id = property(_refuse)
    digest = property(_refuse)
    types = property(_refuse)
    entry = capability_status = extract = normalize = sanitize = _refuse


class _CompatibilityView:
    """An older-shaped view of one ``RegistryV3``, usable only inside its ``with`` block and on its own thread."""

    __slots__ = ("_state",)

    def __init__(self, registry, owner_rules):
        self._state = (registry, owner_rules, threading.get_ident())

    def _close(self):
        self._state = None

    def _live(self):
        state = self._state
        if state is None or state[2] != threading.get_ident():
            raise _unsupported()
        return state

    @property
    def registry_id(self):
        return self._live()[0]._identifier

    @property
    def digest(self):
        return self._live()[0]._document_digest

    @property
    def types(self):
        return self._live()[0].type_keys

    def entry(self, type_key):
        try:
            return self._live()[0]._entries[type_key]
        except (KeyError, TypeError):
            raise RegistryError(E.RESOURCE_TYPE_UNKNOWN, "type is not registered") from None

    def capability_status(self, type_key, capability):
        return R.Registry.capability_status(self, type_key, capability)

    def normalize(self, type_key, native):
        return R.Registry.normalize(self, type_key, native)

    def sanitize(self, type_key, native):
        return R.Registry.sanitize(self, type_key, native)

    def extract(self, binding, type_key, native):
        """The host's identity of one native object. For an owner-scoped type only the name comes from the object."""
        registry, owner_rules, _thread = self._live()
        entry = self.entry(type_key)
        if type_key not in registry._owner:
            return R.Registry.extract(self, binding, type_key, native)
        if not isinstance(native, dict):
            raise RegistryError(E.NATIVE_OBJECT_INVALID, "native object must be a JSON object")
        if type_key not in owner_rules:
            raise IdentityError(E.IDENTITY_GENERATION_INVALID, "no host generation was assigned to the type")
        segments, generation = owner_rules[type_key]
        owner = dataclasses.replace(binding, scope=binding.scope[:segments], sub_scopes=frozenset())
        name = R._scalar_text(R._lookup(native, entry.native_id_path), "native_id")
        return I.make_identity(owner, type_key, name, generation=generation, name_based=True,
                               case_insensitive=entry.case_insensitive)


def _as_v2(item):
    """One 0.3 entry as the 0.2 entry with the same remaining rules, and whether it is owner-scoped."""
    R._exact(item, R._ENTRY, "type entry")
    ident = item["identity"]
    R._exact(ident, _IDENTITY, "identity")
    if not isinstance(ident["scope"], str) or ident["scope"] not in SCOPES:
        raise R._bad("identity.scope must be binding or owner")
    plain = {k: v for k, v in ident.items() if k != "scope"}
    if ident["scope"] == "binding":
        if isinstance(ident["generation"], dict):
            raise R._bad("a host generation is only for owner-scoped types")
        return dict(item, identity=plain), False
    if ident["kind"] != "name" or ident["sub_scope"] is not None:
        raise R._bad("an owner-scoped type is name-based and has no sub-scope")
    if ident["generation"] != HOST_GENERATION:
        raise R._bad("an owner-scoped type needs the host generation rule")
    if item["relationships"] != []:
        raise R._bad("an owner-scoped type declares no relationship")
    caps = item["capabilities"]
    if not isinstance(caps, dict) or caps.get("declared") != list(OWNER_CAPABILITIES):
        raise R._bad("an owner-scoped type declares exactly the inventory capability")
    # The 0.2 rules want a path for a name-based type. The native identifier's own path adds no rule and is dropped.
    plain["generation"] = plain["native_id"]
    return dict(item, identity=plain), True


def from_document(doc):
    if not isinstance(doc, dict) or "contract_version" not in doc:
        raise R._bad("registry must be an object with contract_version")
    if doc["contract_version"] != REGISTRY_VERSION:
        raise RegistryError(E.REGISTRY_VERSION_UNSUPPORTED, f"expected {REGISTRY_VERSION}")
    R._exact(doc, R._TOP, "registry")
    try:
        document_digest = canonical.digest(doc)
    except ContractError:
        raise R._bad("registry is not canonical JSON") from None
    items, owner = [], set()
    for item in R._list(doc["types"], "types", R.MAX_TYPES, minimum=1):
        plain, owned = _as_v2(item)
        items.append(plain)
        if owned:
            owner.add(item["type"] if isinstance(item["type"], str) else None)
    for item in items:
        for edge in item["relationships"] if isinstance(item["relationships"], list) else ():
            if isinstance(edge, dict) and isinstance(edge.get("target"), str) and edge["target"] in owner:
                raise R._bad("a relationship may not target an owner-scoped type")
    # Every remaining rule is the 0.2 rule, applied by the 0.2 loader to the same entries. Only its entries are kept.
    checked = R.from_document(dict(doc, contract_version=R.REGISTRY_VERSION_V2, types=items))
    entries = {key: dataclasses.replace(checked.entry(key), generation_path=None) if key in owner else
               checked.entry(key) for key in checked.types}
    return RegistryV3(checked.registry_id, document_digest, entries, owner)


def load(data):
    """Validate registry bytes under the canonical JSON profile and this contract."""
    try:
        doc = canonical.loads(data)
    except ContractError:
        raise R._bad("registry is not canonical-profile JSON") from None
    return from_document(doc)
