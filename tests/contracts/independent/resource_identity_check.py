"""Independent checker for the ca-resource-identity/0.1 vectors (CA-MS-03, URM-001).

Written separately from ``cloud_autopsy.core.identity`` and importing nothing from the product package:
encoding uses ``urllib.parse.quote`` (whose always-safe set is exactly the unreserved set), decoding uses
``urllib.parse.unquote_to_bytes`` plus a re-quote round trip, and extraction walks the registry JSON
directly. It recomputes every expected identifier in the vector file and checks every invalid vector
is rejected for a reason in the same family. Independence is limited: the same author wrote both, so
this is a cross-check of the written rules, not independent review.

Usage: python -I resource_identity_check.py <vectors.json> <registry.json>   (prints PASS or FAIL lines)
"""

import json
import re
import sys
import unicodedata
from urllib.parse import quote, unquote_to_bytes

BAD_CATEGORIES = {"Cc", "Cf", "Cs", "Zl", "Zp"}
TYPE_RE = re.compile(r"^[a-z][a-z0-9]{1,15}(\.[a-z][A-Za-z0-9]{0,47}){1,4}$")
PROVIDER_RE = re.compile(r"^[a-z][a-z0-9]{1,15}$")
GEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:+-]{0,63}$")
ENC_RE = re.compile(r"^([A-Za-z0-9._~-]|%[0-9A-F]{2})+$")


def text_ok(s):
    if not isinstance(s, str) or not 1 <= len(s) <= 512:
        return False
    try:
        s.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return all(unicodedata.category(c) not in BAD_CATEGORIES for c in s) and unicodedata.normalize("NFC", s) == s


def enc(s):
    if not text_ok(s):
        raise ValueError("text")
    return quote(s.encode("utf-8"), safe="")


def dec(e):
    if not ENC_RE.match(e):
        raise ValueError("encoding")
    try:
        s = unquote_to_bytes(e).decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("encoding") from None
    if not text_ok(s):
        raise ValueError("text")
    if quote(s.encode("utf-8"), safe="") != e:
        raise ValueError("encoding")
    return s


def parse(car):
    f = car.split(":")
    if len(f) != 6 or f[0] != "car" or not PROVIDER_RE.match(f[1]) or not TYPE_RE.match(f[4]):
        raise ValueError("malformed")
    seg = f[3].split("/")
    if not 1 <= len(seg) <= 8:
        raise ValueError("malformed")
    parts = [dec(f[2])] + [dec(s) for s in seg] + [dec(f[5])]
    if f[4].split(".")[0] != f[1]:
        raise ValueError("provider")
    return parts


def walk(obj, path):
    for p in path.split("."):
        if not isinstance(obj, dict) or p not in obj:
            return None
        obj = obj[p]
    return obj


def scalar(v):
    if isinstance(v, bool) or v is None:
        raise ValueError("native")
    if isinstance(v, int):
        if v < 0:
            raise ValueError("native")
        return str(v)
    if isinstance(v, str) and v:
        return v
    raise ValueError("native")


def extract(types, binding, type_key, native):
    entry = types.get(type_key)
    if entry is None:
        raise ValueError("unknown")
    if entry["provider"] != binding["provider"]:
        raise ValueError("provider")
    ident = entry["identity"]
    ci = ident["case"] == "insensitive"

    def fold(s):
        if ci:
            if not s.isascii():
                raise ValueError("text")
            return s.lower()
        return s

    native_id = fold(scalar(walk(native, ident["native_id"])))
    scope = list(binding["scope"])
    if ident["sub_scope"]:
        sub = fold(scalar(walk(native, ident["sub_scope"])))
        if sub not in binding["sub_scopes"]:
            raise ValueError("scope")
        scope.append(sub)
    gen = None
    if ident["kind"] == "name":
        gen = scalar(walk(native, ident["generation"]))
        if not GEN_RE.match(gen):
            raise ValueError("generation")
    car = "car:%s:%s:%s:%s:%s" % (binding["provider"], enc(binding["partition"]), "/".join(enc(s) for s in scope),
                                  type_key, enc(native_id))
    return car, gen


FAMILY = {"identity_malformed": "malformed", "identity_encoding_invalid": "encoding",
          "identity_text_invalid": "text", "identity_provider_mismatch": "provider",
          "identity_scope_violation": "scope", "identity_generation_invalid": "generation",
          "native_object_invalid": "native", "resource_type_unknown": "unknown"}


def main(argv):
    with open(argv[1], encoding="utf-8") as fh:
        vec = json.load(fh)
    with open(argv[2], encoding="utf-8") as fh:
        types = {t["type"]: t for t in json.load(fh)["types"]}
    failures = []
    for c in vec["extract_valid"]:
        got = extract(types, vec["bindings"][c["binding"]], c["type"], c["native"])
        if got != (c["car"], c["generation"]):
            failures.append(c["id"])
        if parse(c["car"]) is None:
            failures.append(c["id"])
    for c in vec["extract_invalid"]:
        try:
            extract(types, vec["bindings"][c["binding"]], c["type"], c["native"])
            failures.append(c["id"])
        except ValueError as exc:
            if str(exc) != FAMILY[c["error"]]:
                failures.append(c["id"] + ":" + str(exc))
    for c in vec["components"]:
        if enc(c["text"]) != c["encoded"] or dec(c["encoded"]) != c["text"]:
            failures.append("component:" + c["encoded"])
    for c in vec["parse_invalid"]:
        try:
            parse(c["car"])
            failures.append(c["id"])
        except ValueError as exc:
            if str(exc) != FAMILY[c["error"]]:
                failures.append(c["id"] + ":" + str(exc))
    total = sum(len(vec[k]) for k in ("extract_valid", "extract_invalid", "components", "parse_invalid"))
    if failures:
        print("FAIL " + " ".join(failures))
        return 1
    print(f"PASS {total} vectors")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
