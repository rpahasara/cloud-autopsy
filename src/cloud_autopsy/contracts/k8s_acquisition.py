"""Shared Kubernetes acquisition primitives (G13, CA5-GPT-005). Provisional, unreviewed.

One implementation of the acquisition rules that the legacy collector (``collector/client.py``,
``collector/watch.py``) and the CA-MS-05 adapter (``worker/adapters/k8s_adapter/continuity.py``) apply in the
same way. Every function is deterministic and works on already decoded values; nothing here performs a request,
reads a clock, a file, the environment, a credential or a cluster configuration file, or touches a database.
Each function returns a neutral code; each caller maps it to its own vocabulary (for example ``denied`` becomes
the collector's ``denied`` and the adapter's ``permission_denied``), so neither caller's recorded or reported
values change.

Rules owned here:

- ``classify_status``: what a non-200 HTTP status means (one table for both list paths and both watch paths).
- ``check_list_page``: the shape of one list page (an object of the expected ``apiVersion`` and list ``kind``,
  an object ``metadata`` and a list ``items``).
- ``ListAttempt``: one attempt at a paginated list. Every page must report the collection resourceVersion of
  the first page (equality only; resourceVersions are never ordered here); a UID may appear once. A restart
  begins a new attempt, so nothing of the previous one is carried over.
- ``may_restart``: the bound on restarts after an expired (HTTP 410) list.
- ``next_continue_token``: the end of a list, or the next opaque continue token (non-empty printable ASCII of
  at most ``MAX_TOKEN_CHARS`` characters).
- ``classify_watch_event``: the envelope of one decoded watch line, and what an ``ERROR`` event means.

Not owned here, deliberately (caller policy, recorded in docs/platform/ca-ms-05/g13-shared-acquisition.md):
the four intentional divergences (a resourceVersion change between pages, the page bound and partial lists,
a repeated continue token, throttling and Retry-After); the syntax each caller accepts for a resourceVersion;
JSON decoding and size bounds; projection; watch-line framing; and how watch events are applied.

Physical copies. This file is the single source. The adapter runs under Landlock with only ``worker/adapters``
readable, so it cannot import ``cloud_autopsy.contracts``, and the collector layer may not import the worker
layer (``tools/supply_chain/supply_chain.py`` ``LAYER_RULES``). ``worker/adapters/k8s_adapter/k8s_acquisition.py``
is therefore a byte-identical copy of this file, enforced by ``tests/contracts/test_k8s_acquisition.py``.
Change this file and copy it; never change the copy alone. The file has no imports, so the same bytes work in
both places.
"""

MAX_TOKEN_CHARS = 8192
EVENT_TYPES = ("ADDED", "MODIFIED", "DELETED", "BOOKMARK", "ERROR")

# Neutral status codes (``classify_status``).
OK = "ok"
EXPIRED = "expired"            # 410: the resourceVersion or continue token is too old
DENIED = "denied"              # 401, 403
THROTTLED = "throttled"        # 429
NOT_FOUND = "not_found"        # 404
BAD_REQUEST = "bad_request"    # 400, 405, 406, 415, 422
UNAVAILABLE = "unavailable"    # anything else

# Neutral list-page codes (``check_list_page``).
PAGE_NOT_OBJECT = "page_not_object"
PAGE_TYPE_MISSING = "page_type_missing"      # apiVersion or kind is not a string
PAGE_TYPE_MISMATCH = "page_type_mismatch"    # another apiVersion or list kind was served
PAGE_METADATA_INVALID = "page_metadata_invalid"
PAGE_ITEMS_INVALID = "page_items_invalid"

TOKEN_INVALID = "continue_token_invalid"

# Neutral watch-event codes (``classify_watch_event``); None for ADDED, MODIFIED, DELETED and BOOKMARK.
EVENT_INVALID = "event_invalid"


def printable(text, max_len):
    """True for a non-empty ``str`` of at most ``max_len`` printable ASCII characters (space included)."""
    return isinstance(text, str) and 0 < len(text) <= max_len and all(0x20 <= ord(c) < 0x7f for c in text)


def classify_status(status):
    """The neutral meaning of an HTTP status."""
    if status == 200:
        return OK
    if status == 410:
        return EXPIRED
    if status in (401, 403):
        return DENIED
    if status == 429:
        return THROTTLED
    if status == 404:
        return NOT_FOUND
    if status in (400, 405, 406, 415, 422):
        return BAD_REQUEST
    return UNAVAILABLE


def check_list_page(page, api_version, list_kind):
    """``(code, metadata, items)`` for one decoded list page; ``code`` is None when the page is well shaped.

    Checked in this order: an object; string ``apiVersion`` and ``kind``; the expected ``apiVersion`` and list
    ``kind``; an object ``metadata``; a list ``items``. The page's resourceVersion is not checked here: its
    syntax is caller policy, its consistency is ``ListAttempt.same_collection``."""
    if not isinstance(page, dict):
        return PAGE_NOT_OBJECT, None, None
    if not isinstance(page.get("apiVersion"), str) or not isinstance(page.get("kind"), str):
        return PAGE_TYPE_MISSING, None, None
    if page["apiVersion"] != api_version or page["kind"] != list_kind:
        return PAGE_TYPE_MISMATCH, None, None
    metadata, items = page.get("metadata"), page.get("items")
    if not isinstance(metadata, dict):
        return PAGE_METADATA_INVALID, None, None
    if not isinstance(items, list):
        return PAGE_ITEMS_INVALID, None, None
    return None, metadata, items


class ListAttempt:
    """One attempt at a paginated list. A restart begins a new attempt: nothing is carried over."""

    __slots__ = ("collection_rv", "uids")

    def __init__(self):
        self.collection_rv = None
        self.uids = set()

    def same_collection(self, page_rv):
        """True when ``page_rv`` is this attempt's collection resourceVersion (the first page sets it).

        Equality only: resourceVersions are opaque here and are never ordered."""
        if self.collection_rv is None:
            self.collection_rv = page_rv
            return True
        return page_rv == self.collection_rv

    def first_sighting(self, uid):
        """False when ``uid`` was already seen in this attempt (a duplicate item); otherwise records it."""
        if uid in self.uids:
            return False
        self.uids.add(uid)
        return True


def may_restart(restarts, max_restarts):
    """True when a list may begin a new attempt: fewer than ``max_restarts`` restarts were made."""
    return restarts < max_restarts


def next_continue_token(metadata):
    """``(token, code)`` from a page's ``metadata``.

    ``(None, None)``: the list is complete (``continue`` absent, null or empty). ``(token, None)``: fetch the
    next page with ``token``. ``(None, TOKEN_INVALID)``: any other value (not a string, not printable ASCII, or
    longer than ``MAX_TOKEN_CHARS``); the list fails."""
    value = metadata.get("continue")
    if value is None or value == "":
        return None, None
    if not printable(value, MAX_TOKEN_CHARS):
        return None, TOKEN_INVALID
    return value, None


def classify_watch_event(doc):
    """``(code, type, object)`` for one decoded watch line.

    ``code`` is ``EVENT_INVALID`` (not an event envelope: not an object, an unknown ``type`` or a non-object
    ``object``; ``type`` and ``object`` are then None); for ``ERROR``, ``EXPIRED`` (``code`` 410), ``DENIED``
    (401, 403) or ``UNAVAILABLE`` (anything else); None for ``ADDED``, ``MODIFIED``, ``DELETED`` and
    ``BOOKMARK``."""
    kind = doc.get("type") if isinstance(doc, dict) else None
    obj = doc.get("object") if isinstance(doc, dict) else None
    if kind not in EVENT_TYPES or not isinstance(obj, dict):
        return EVENT_INVALID, None, None
    if kind == "ERROR":
        code = obj.get("code")
        if code == 410:
            return EXPIRED, kind, obj
        return (DENIED if code in (401, 403) else UNAVAILABLE), kind, obj
    return None, kind, obj
