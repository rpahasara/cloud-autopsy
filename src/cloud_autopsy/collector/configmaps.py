"""Declared projection ConfigMaps (CA-P2-007c R2, decision D8; protocol section 11.1).

Opt-in only. Nothing here runs unless a ConfigMap declaration is given, and the collector's allowlist for every
other resource is unchanged.

**Declaration.** At most eight entries ``(configmap, data_key, config_key)``, for example
``("checkout-api-limits", "pool.maxConnections", "pool.maxConnections")``. Names are validated; ``config_key``
must be a catalog key a mechanism maps (``pool.maxConnections``); credential-like names are refused. Since
decision D13 a data key must *be* its catalog key (the engine maps a ``configmap_change`` by its ``data_key``), and
a ConfigMap declares at most one key: a ``configmap_change``'s evidence identity is (source, ConfigMap UID,
resourceVersion), so two declared keys of one ConfigMap changed by one update would share an identity and be
quarantined as a conflict. The declaration's digest (``declaration_digest``) is written into the recording
header, so a recording names exactly what it was allowed to read.

**Dedicated projection only.** A declared ConfigMap must be a projection: its ``data`` holds only declared keys,
and it has no ``binaryData``. A general application ConfigMap (for example the workload's script) fails this and
is refused at run time, never partially read.

**In-memory sanitization.** ``project`` reduces one received object, in memory, to::

  {"metadata": {"name", "namespace", "uid", "resourceVersion"}, "values": {data_key: "<canonical int>" | None},
   "invalid": [data_key, ...], "refused": None | "<code>"}

Every value kept is a canonical non-negative integer of at most six digits (``collector/limits.py`` rule). A
declared key that is missing or whose value is not such an integer keeps ``None`` and is listed in ``invalid``;
its value is discarded. Undeclared key names, values, annotations, labels, ``binaryData``, ``managedFields``
(including ``manager``, a client-supplied string that is never an authenticated actor) and the raw object are
discarded and never returned.

**Value-free errors.** ``ConfigMapError`` carries a fixed code and, at most, a declared catalog key. It never
carries a value, an undeclared key name or any part of a response.

**Residual risk (accepted by D8).** Kubernetes has no field-level authorization for ConfigMaps: a permitted read
delivers the whole object to this process's memory before ``project`` reduces it. The projection ConfigMap's
minimal content bounds what that exposure can be. Nothing received is written to disk, logged or spooled.
"""

import hashlib
import re

from ..contracts import canonical
from ..contracts.evidence import _CREDENTIAL_KEY
from . import client as cl
from . import limits as LIM

DECLARATION_VERSION = "ca-configmap-declaration/0.1-provisional"
MAX_DECLARATIONS = 8
CATALOG_KEYS = ("pool.maxConnections",)   # mechanism catalog 0.1: SYMPTOM_BY_CONFIG_KEY (engine/mechanisms.py)
DATA_KEY = re.compile(r"[A-Za-z0-9._-]{1,253}", re.ASCII)
VALUE = LIM.VALUE
REFUSALS = ("projection_not_dedicated", "binary_data_present", "metadata_invalid", "not_declared",
            "object_not_configmap")


class ConfigMapError(ValueError):
    """A refused declaration or object. ``code`` is fixed; ``config_key`` is a declared catalog key or None."""

    def __init__(self, code, config_key=None):
        self.code, self.config_key = code, config_key
        super().__init__(code if config_key is None else f"{code} ({config_key})")


def check_declaration(entries):
    """Validated declaration: a sorted tuple of (configmap, data_key, config_key). Refuses anything else."""
    if not isinstance(entries, (list, tuple)) or not 1 <= len(entries) <= MAX_DECLARATIONS:
        raise ConfigMapError("declaration_size_invalid")
    out = set()
    for item in entries:
        if isinstance(item, dict):
            if set(item) != {"configmap", "data_key", "config_key"}:
                raise ConfigMapError("declaration_entry_invalid")
            item = (item["configmap"], item["data_key"], item["config_key"])
        if not isinstance(item, (list, tuple)) or len(item) != 3 or not all(isinstance(v, str) for v in item):
            raise ConfigMapError("declaration_entry_invalid")
        configmap, data_key, config_key = item
        if not cl.CONFIGMAP_NAME.fullmatch(configmap) or not DATA_KEY.fullmatch(data_key):
            raise ConfigMapError("declaration_name_invalid")
        if config_key not in CATALOG_KEYS:
            raise ConfigMapError("declaration_key_not_in_catalog")
        if data_key != config_key:
            raise ConfigMapError("declaration_key_mismatch")
        if _CREDENTIAL_KEY.search(configmap) or _CREDENTIAL_KEY.search(data_key):
            raise ConfigMapError("declaration_credential_like")
        out.add((configmap, data_key, config_key))
    if len({(c, d) for c, d, _ in out}) != len(out) or len(out) != len(entries):
        raise ConfigMapError("declaration_duplicate")
    if len({c for c, _, _ in out}) != len(out):
        raise ConfigMapError("declaration_identity_conflict")   # one declared key per ConfigMap (D13)
    return tuple(sorted(out))


def as_records(declaration):
    return [{"configmap": c, "data_key": d, "config_key": k} for c, d, k in declaration]


def declaration_record(declaration):
    return {"version": DECLARATION_VERSION, "entries": as_records(declaration)}


def declaration_digest(declaration):
    return "sha256:" + hashlib.sha256(canonical.canonical_bytes(declaration_record(declaration))).hexdigest()


def names(declaration):
    return tuple(sorted({c for c, _, _ in declaration}))


def keys_of(declaration, configmap):
    """{data_key: config_key} declared for ``configmap``."""
    return {d: k for c, d, k in declaration if c == configmap}


def _meta_text(value, max_len=253):
    return value if isinstance(value, str) and 0 < len(value) <= max_len and value.isprintable() \
        and value.isascii() else None


def project(item, declaration, namespace, counts):
    """The sanitized projection of one received ConfigMap object (see the module docstring). Never raises for
    the object's content: a refused object returns ``refused`` set and no values. ``counts`` gets codes only."""
    def count(code):
        counts[code] = counts.get(code, 0) + 1

    item = item if isinstance(item, dict) else {}
    meta = item.get("metadata") if isinstance(item.get("metadata"), dict) else {}
    out_meta = {}
    for key in ("name", "namespace", "uid", "resourceVersion"):
        value = _meta_text(meta.get(key))
        if value is not None:
            out_meta[key] = value
    result = {"metadata": out_meta, "values": {}, "invalid": [], "refused": None}
    name = out_meta.get("name")
    if item.get("kind", "ConfigMap") != "ConfigMap":
        result["refused"] = "object_not_configmap"
    elif set(out_meta) != {"name", "namespace", "uid", "resourceVersion"} or out_meta["namespace"] != namespace:
        result["refused"] = "metadata_invalid"
    elif name not in names(declaration):
        result["refused"] = "not_declared"
    else:
        data = item.get("data") if isinstance(item.get("data"), dict) else {}
        binary = item.get("binaryData")
        declared = keys_of(declaration, name)
        if binary not in (None, {}):
            result["refused"] = "binary_data_present"
        elif not set(data) <= set(declared) or (item.get("data") is not None and not isinstance(item.get("data"), dict)):
            result["refused"] = "projection_not_dedicated"
        else:
            for data_key in sorted(declared):
                value = data.get(data_key)
                if isinstance(value, str) and VALUE.fullmatch(value):
                    result["values"][data_key] = value
                else:
                    result["values"][data_key] = None
                    result["invalid"].append(data_key)
                    count("configmap_value_invalid")
    if result["refused"] is not None:
        result["values"], result["invalid"] = {}, []
        count(f"configmap_{result['refused']}")
    if meta.get("managedFields"):
        count("managed_fields_discarded")
    return result


def parse_list(body, declaration, namespace, counts):
    """(collection resourceVersion, [projection]) of a field-selected list body, or raises ``ConfigMapError``.
    The body is parsed in memory under ``MAX_CONFIGMAP_BYTES`` and dropped; only projections are returned."""
    if not isinstance(body, (bytes, bytearray)) or len(body) > cl.MAX_CONFIGMAP_BYTES:
        raise ConfigMapError("response_too_large")
    try:
        page = canonical.loads(bytes(body), canonical.Limits(max_bytes=cl.MAX_CONFIGMAP_BYTES))
    except Exception:  # noqa: BLE001 -- any parse failure is one value-free code
        raise ConfigMapError("response_not_strict_json") from None
    meta = page.get("metadata") if isinstance(page, dict) else None
    items = page.get("items") if isinstance(page, dict) else None
    if not isinstance(page, dict) or page.get("kind") != "ConfigMapList" or page.get("apiVersion") != "v1" \
            or not isinstance(meta, dict) or not isinstance(items, list) or len(items) > 1:
        raise ConfigMapError("list_shape_invalid")
    collection_rv = meta.get("resourceVersion")
    if not isinstance(collection_rv, str) or not cl.rv.is_valid(collection_rv):
        raise ConfigMapError("collection_rv_invalid")
    if meta.get("continue") not in (None, ""):
        raise ConfigMapError("list_shape_invalid")   # a field-selected list of one object never pages
    return collection_rv, [project(i, declaration, namespace, counts) for i in items]
