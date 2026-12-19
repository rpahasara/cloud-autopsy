"""Deterministic synthetic AWS transport and fixtures (CA-MS-06 Tier 1 synthetic stage). Synthetic data only.

No AWS endpoint, SDK, signature or credential exists here. The fixture transport answers each request from
a checked-in fixture document (``ca-aws-fixture/0.1``)::

    {"fixture_version": "ca-aws-fixture/0.1", "synthetic": true, "fixture_id": "...", "description": "...",
     "responses": {"<service>:<Action>[#<NextToken>]": [response, ...]}}

A request key is ``service:Action``, plus ``#`` and the pagination token for a follow-up page. Each request
consumes the next scripted response for its key; an unscripted request answers HTTP 400 with the error code
``ca_unscripted`` (the adapter reports ``adapter_error``). Responses:

``{"status": 200, "body": {...}}``          an SDK-shaped JSON body (the shape boto3 would return, not the
                                            EC2 Query/XML or CloudTrail JSON wire protocols);
``{"status": n, "error": "Code", "headers": {...}}``  a provider error, e.g. ``RequestLimitExceeded``;
``{"status": 200, "raw": "..."}``           exact body text (malformed JSON, duplicate keys);
``{"status": 200, "pad": n, "body": {...}}`` a body followed by ``n`` spaces (size limits);
``{"fail": "timeout" | "connection"}``      a transport failure.

``FakeClock`` is a deterministic millisecond clock: each request advances it by 1 ms and ``sleep`` by the
requested time. Every identifier and value in the fixtures is invented; the account IDs are reserved
synthetic values, never real accounts.
"""

import json
import math
import os
import re

FIXTURE_VERSION = "ca-aws-fixture/0.1"
FIXTURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures")
FIXTURE_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
MAX_FIXTURE_BYTES = 4 * 1024 * 1024
MAX_RESPONSE_BYTES = 262_144  # PROVISIONAL: one page of one response
_SURROGATE = re.compile("[\ud800-\udfff]")


class TransportFailure(Exception):
    def __init__(self, kind):
        super().__init__(kind)
        self.kind = kind  # timeout | connection


class Response:
    def __init__(self, status, body, headers=None, error=None):
        self.status, self.body, self.headers, self.error = status, body, dict(headers or {}), error


class FakeClock:
    def __init__(self, start=0):
        self.now = start

    def __call__(self):
        return self.now

    def sleep(self, ms):
        self.now += max(0, int(ms))


class BodyInvalid(Exception):
    pass


def _no_duplicates(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise BodyInvalid("duplicate key")
        out[key] = value
    return out


def _no_constant(name):
    raise BodyInvalid("non-finite number")


def _finite(text):
    value = float(text)
    if not math.isfinite(value):
        raise BodyInvalid("non-finite number")  # an exponent overflow such as 1e400 (AWS-GPT-004)
    return value


def _no_surrogates(value, depth=0):
    """Refuse strings (keys and values) holding a lone surrogate: an escaped ``\\ud800`` decodes to text that
    cannot be encoded as UTF-8 (AWS-GPT-004). Valid escaped surrogate pairs decode to one character."""
    if depth > 128:
        raise BodyInvalid("too deep")
    if isinstance(value, str):
        if _SURROGATE.search(value):
            raise BodyInvalid("lone surrogate")
    elif isinstance(value, dict):
        for key, item in value.items():
            _no_surrogates(key, depth + 1)
            _no_surrogates(item, depth + 1)
    elif isinstance(value, list):
        for item in value:
            _no_surrogates(item, depth + 1)


def strict_loads(data):
    """Parse one response body: UTF-8 JSON object, no duplicate keys, no NaN/Infinity, no non-finite number
    (exponent overflow), no lone surrogate, bounded size. Raises ``BodyInvalid`` (a fixed reason, never the
    offending value) for anything else; no other exception escapes. Bytes or ``str`` are accepted.

    Numbers are not projected by this adapter; underflow (``1e-400`` reads as ``0.0``) is therefore not
    material and not refused. This is the adapter's own decoder: no equivalence with the platform's canonical
    decoder is claimed."""
    if isinstance(data, str):
        if _SURROGATE.search(data):
            raise BodyInvalid("lone surrogate")
        data = data.encode("utf-8")
    if len(data) > MAX_RESPONSE_BYTES:
        raise BodyInvalid("too large")
    try:
        doc = json.loads(data.decode("utf-8"), object_pairs_hook=_no_duplicates, parse_constant=_no_constant,
                         parse_float=_finite)
    except (UnicodeDecodeError, ValueError, RecursionError) as exc:
        if isinstance(exc, BodyInvalid):
            raise
        raise BodyInvalid("malformed") from None
    if not isinstance(doc, dict):
        raise BodyInvalid("not an object")
    _no_surrogates(doc)
    return doc


def request_key(service, action, token=None, subject=None):
    """``service:Action[?subject][#token]``; ``subject`` names the resource of a per-resource read."""
    return f"{service}:{action}" + (f"?{subject}" if subject is not None else "") + \
        (f"#{token}" if token is not None else "")


class FixtureTransport:
    """Scripted responses; records every request key (for tests) and never opens a socket."""

    def __init__(self, fixture, clock):
        if not isinstance(fixture, dict) or fixture.get("fixture_version") != FIXTURE_VERSION or \
                fixture.get("synthetic") is not True:
            raise ValueError("not a synthetic ca-aws-fixture/0.1 document")
        self._responses = {k: list(v) for k, v in fixture["responses"].items()}
        self._clock = clock
        self.requests = []

    def call(self, service, action, token=None, subject=None):
        """One API call. Returns a ``Response`` whose ``body`` is raw bytes (never parsed here)."""
        key = request_key(service, action, token, subject)
        self.requests.append(key)
        self._clock.now += 1
        queue = self._responses.get(key)
        if not queue:
            return Response(400, b"", error="ca_unscripted")
        spec = queue.pop(0)
        if "fail" in spec:
            raise TransportFailure(spec["fail"])
        status = spec.get("status", 200)
        if "error" in spec:
            return Response(status, b"", spec.get("headers"), spec["error"])
        if "raw" in spec:
            body = spec["raw"].encode("utf-8")
        else:
            body = json.dumps(spec.get("body", {}), sort_keys=True).encode("utf-8") + b" " * spec.get("pad", 0)
        return Response(status, body, spec.get("headers"))


def load(name):
    """Load a checked-in fixture by name (``[a-z][a-z0-9_]*``; no paths)."""
    if not isinstance(name, str) or not FIXTURE_NAME.fullmatch(name):
        raise ValueError("fixture name is malformed")
    path = os.path.join(FIXTURE_DIR, name + ".json")
    with open(path, "rb") as fh:
        data = fh.read(MAX_FIXTURE_BYTES + 1)
    if len(data) > MAX_FIXTURE_BYTES:
        raise ValueError("fixture is too large")
    return json.loads(data.decode("utf-8"))
