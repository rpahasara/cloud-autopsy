"""Bounded adapter-side CAR formatter for protocol 0.4 relationship targets (CA-MS-06, B-1). Pure; stdlib only.

The isolated adapter cannot import trusted core or application code, so this module formats canonical resource
identifiers itself, for a deliberately narrow domain: every component is non-empty printable ASCII
(``0x21``-``0x7E``) of at most ``MAX_COMPONENT_CHARS`` characters, which covers the AWS partitions, account IDs,
regions, type keys and ARNs this adapter emits. Anything outside that domain is a ``ValueError``, never a
best-effort spelling. Inside it, the output is exactly ``cloud_autopsy.core.identity.format_car`` (percent-encode
every byte outside ``A-Z a-z 0-9 - . _ ~`` with uppercase hex; ``car:provider:partition:scope/...:type:native``);
the equivalence is a test obligation (``tests/app/test_relationship_identity.py``).

The host is authoritative: it rebuilds every relationship target CAR from the trusted binding and refuses any
spelling that differs (the protocol 0.4 relationship target rules). This formatter only lets the adapter propose it.
"""

import re

SCHEME = "car"
MAX_COMPONENT_CHARS = 512   # as the identity contract
MAX_SCOPE_SEGMENTS = 8      # as the identity contract
MAX_CAR_BYTES = 1024        # as protocol 0.4 for relationship targets
PROVIDER = re.compile(r"[a-z][a-z0-9]{1,15}", re.ASCII)
TYPE_KEY = re.compile(r"[a-z][a-z0-9]{1,15}(?:\.[a-z][A-Za-z0-9]{0,47}){1,4}", re.ASCII)  # as the identity contract
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")


def _encode(text):
    if not isinstance(text, str) or not 1 <= len(text) <= MAX_COMPONENT_CHARS or \
            not all("\x21" <= ch <= "\x7e" for ch in text):
        raise ValueError("car component is outside the adapter formatter's domain")
    return "".join(ch if ch in _UNRESERVED else f"%{ord(ch):02X}" for ch in text)


def format_car(provider, partition, scope, type_key, native_id):
    """The CAR for these parts, or ``ValueError`` when any part is outside the bounded domain."""
    if not isinstance(provider, str) or not PROVIDER.fullmatch(provider):
        raise ValueError("car provider is malformed")
    if not isinstance(type_key, str) or not TYPE_KEY.fullmatch(type_key) or \
            type_key.split(".", 1)[0] != provider:
        raise ValueError("car type key is malformed or belongs to another provider")
    if not isinstance(scope, tuple) or not 1 <= len(scope) <= MAX_SCOPE_SEGMENTS:
        raise ValueError("car scope is malformed")
    text = ":".join((SCHEME, provider, _encode(partition), "/".join(_encode(s) for s in scope), type_key,
                     _encode(native_id)))
    if len(text) > MAX_CAR_BYTES:
        raise ValueError("car exceeds the relationship target bound")
    return text
