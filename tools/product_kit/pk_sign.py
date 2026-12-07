"""CA-P2-007c product kit: authenticated custody with SSH signatures (findings F6 and F7).

Chain of trust, every link verified and every failure refused:

  trust root            the product owner's public key. The verifier obtains the key's fingerprint from the owner
                        out of band and gives it to the kit; the kit refuses a trust-root file that does not match
                        it, so whoever holds the files (for example the executor) cannot substitute a key.
  signer registry       owner-signed (namespace ca-pk-signers): each person's principal, roles and public key, and
                        the revoked keys. Serial-numbered and hash-chained, so a rollback or fork is refused and a
                        revocation can never be withdrawn.
  appointments          owner-signed (ca-pk-appointments), bound to the registry, protocol, candidate commit and
                        toolkit manifest, with an identifier and an expiry.
  declarations          each signed by the appointee's own key (ca-pk-declaration), bound to protocol and candidate.
  anchors               signed by the appointed truth custodian (ca-pk-anchor), bound to the seal, session,
                        candidate, toolkit, protocol and appointments.

Signatures are made by each person on their own machine with ``ssh-keygen -Y sign`` and verified here with
``ssh-keygen -Y verify`` from OpenSSH, with a fixed argument list, a one-key allowed-signers file and a revocation
file. The kit never signs, never holds a private key and never generates an appointment or a declaration.

Test material: a trust root marked ``test_only`` (principals prefixed ``synthetic-test-``) is accepted only through
the Python API with ``allow_test=True``, which the command line never sets, and a gate passed on test material can
never seal anything. Real material is refused in test mode, so the two never mix.
"""

import base64
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import pk_schemas as S
from pk_common import (PROTOCOL, KitError, canonical, fields, hex64, int_range, is_type, nonempty_str, now_utc,
                       safe_id, sha256, strict_json, utc)

TRUST_ROOT_VERSION = "ca-pk-trust-root/0.1"
REGISTRY_VERSION = "ca-pk-signers/0.1"
NAMESPACES = {"registry": "ca-pk-signers", "appointments": "ca-pk-appointments",
              "declaration": "ca-pk-declaration", "anchor": "ca-pk-anchor"}
KEY_TYPES = ("ssh-ed25519", "sk-ssh-ed25519@openssh.com", "ecdsa-sha2-nistp256",
             "sk-ecdsa-sha2-nistp256@openssh.com")
TEST_PREFIX = "synthetic-test-"
TEST_LABEL = "SYNTHETIC TEST MATERIAL — NOT AN APPOINTMENT, NOT A DECLARATION"
SIG_HEAD = b"-----BEGIN SSH SIGNATURE-----"
SIG_TAIL = b"-----END SSH SIGNATURE-----"
MAX_SIG = 16384
GOOD = re.compile(r'^Good "([a-z-]+)" signature for (\S+) with (\S+) key (SHA256:[A-Za-z0-9+/]{43})\s*$',
                  re.ASCII | re.MULTILINE)


# ---- keys and fingerprints ---------------------------------------------------------------------------------------

def parse_public_key(text, where):
    """``TYPE BASE64`` (no comment); returns the key blob. Only the key types the design allows."""
    nonempty_str(text, where)
    parts = text.split(" ")
    if len(parts) != 2 or parts[0] not in KEY_TYPES:
        raise KitError(f"{where}: must be '<type> <base64>' with type in {list(KEY_TYPES)} and no comment")
    try:
        blob = base64.b64decode(parts[1], validate=True)
    except ValueError:
        raise KitError(f"{where}: malformed key") from None
    n = int.from_bytes(blob[:4], "big")
    if len(blob) < 4 + n or blob[4:4 + n] != parts[0].encode("ascii"):
        raise KitError(f"{where}: the key body does not match its type")
    return blob


def fingerprint(text, where="public key"):
    """OpenSSH's SHA-256 fingerprint of a public key."""
    blob = parse_public_key(text, where)
    return "SHA256:" + base64.b64encode(hashlib.sha256(blob).digest()).decode("ascii").rstrip("=")


def _key(doc, where):
    """A record's ``public_key`` with the ``key_fingerprint`` it claims; both must agree."""
    nonempty_str(doc["key_fingerprint"], f"{where}.key_fingerprint", S.FINGERPRINT)
    if fingerprint(doc["public_key"], f"{where}.public_key") != doc["key_fingerprint"]:
        raise KitError(f"{where}: key_fingerprint does not match public_key")
    return doc["key_fingerprint"]


def _principal(value, test_only, where):
    nonempty_str(value, where, S.PRINCIPAL)
    if value.startswith(TEST_PREFIX) != test_only:
        raise KitError(f"{where}: test principals (and only they) start with {TEST_PREFIX!r}")
    return value


def _test_guard(test_only, allow_test, what):
    if test_only and not allow_test:
        raise KitError(f"{what} is synthetic test material: it never authorizes anything")
    if allow_test and not test_only:
        raise KitError(f"{what}: test mode accepts only synthetic test material")


# ---- signature verification ---------------------------------------------------------------------------------------

def ssh_keygen():
    exe = shutil.which("ssh-keygen")
    if not exe:
        raise KitError("ssh-keygen (OpenSSH) not found: signatures cannot be verified, so nothing is accepted")
    return os.path.realpath(exe)


def _env():
    keep = {k: os.environ[k] for k in ("PATH", "SYSTEMROOT", "WINDIR") if k in os.environ}
    return dict(keep, LC_ALL="C", LANG="C")


def verify_signature(material, signature, principal, namespace, public_key, revoked_keys=()):
    """Verify one detached SSH signature over ``material`` by exactly ``public_key`` acting as ``principal`` in
    ``namespace``. Refuses on any doubt: a revoked key, a missing tool, a non-zero exit, or output that does not
    name the expected namespace, principal and key fingerprint."""
    if namespace not in NAMESPACES.values():
        raise KitError(f"unknown signature namespace {namespace!r}")
    nonempty_str(principal, "signer principal", S.PRINCIPAL)
    if type(material) is not bytes or type(signature) is not bytes:
        raise KitError("material and signature must be bytes")
    body = signature.strip()
    if len(signature) > MAX_SIG or not body.startswith(SIG_HEAD) or not body.endswith(SIG_TAIL):
        raise KitError(f"{namespace}: not an armored SSH signature")
    fp = fingerprint(public_key, f"{principal} key")
    revoked = {fingerprint(k, "revoked key"): k for k in revoked_keys}
    if fp in revoked:
        raise KitError(f"{namespace}: {principal}'s key {fp} is revoked")
    exe = ssh_keygen()
    with tempfile.TemporaryDirectory(prefix="ca-pk-sig-") as tmp:
        d = Path(tmp)
        (d / "allowed_signers").write_bytes(f'{principal} namespaces="{namespace}" {public_key}\n'.encode("ascii"))
        (d / "signature").write_bytes(signature)
        argv = [exe, "-Y", "verify", "-f", str(d / "allowed_signers"), "-I", principal, "-n", namespace,
                "-s", str(d / "signature")]
        if revoked:
            (d / "revoked").write_bytes("".join(k + "\n" for k in sorted(revoked.values())).encode("ascii"))
            argv += ["-r", str(d / "revoked")]
        try:
            done = subprocess.run(argv, input=material, capture_output=True, timeout=60, env=_env())
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise KitError(f"{namespace}: ssh-keygen failed to run ({type(exc).__name__})") from None
    out = done.stdout.decode("utf-8", "replace")
    good = GOOD.findall(out)
    if done.returncode != 0 or len(good) != 1 or good[0][0] != namespace or good[0][1] != principal \
            or good[0][3] != fp:
        raise KitError(f"{namespace}: signature by {principal} refused")
    return {"namespace": namespace, "principal": principal, "key_fingerprint": fp,
            "material_sha256": sha256(material), "signature_sha256": sha256(signature)}


def read_signed(path, what):
    """A signed file and its detached signature ``<path>.sig`` (the ``ssh-keygen -Y sign`` convention)."""
    path = Path(path)
    sig = Path(str(path) + ".sig")
    try:
        return path.read_bytes(), sig.read_bytes()
    except OSError:
        raise KitError(f"{what}: {path} or its signature {sig.name} is missing") from None


# ---- trust root ---------------------------------------------------------------------------------------------------

def validate_trust_root(doc):
    where = "trust root"
    fields(doc, ("record_version", "owner_principal", "public_key", "key_fingerprint", "established_utc",
                 "channel", "test_only"), where)
    if doc["record_version"] != TRUST_ROOT_VERSION:
        raise KitError(f"{where}.record_version: must be {TRUST_ROOT_VERSION}")
    is_type(doc["test_only"], bool, f"{where}.test_only")
    _principal(doc["owner_principal"], doc["test_only"], f"{where}.owner_principal")
    _key(doc, where)
    utc(doc["established_utc"], f"{where}.established_utc")
    nonempty_str(doc["channel"], f"{where}.channel")
    return doc


def load_trust_root(path, expected_fingerprint, allow_test=False):
    """The owner's key, accepted only if it matches the fingerprint the verifier obtained independently."""
    if not expected_fingerprint:
        raise KitError("no owner key fingerprint: obtain it from the product owner out of band (never from the "
                       "executor or the trust-root file itself)")
    nonempty_str(expected_fingerprint, "owner key fingerprint", S.FINGERPRINT)
    if path is None:
        raise KitError("no trust root: authenticated custody needs the product owner's public key")
    doc = validate_trust_root(strict_json(Path(path).read_bytes(), "trust root"))
    if doc["key_fingerprint"] != expected_fingerprint:
        raise KitError("trust root does not match the independently obtained owner fingerprint")
    _test_guard(doc["test_only"], allow_test, "the trust root")
    return doc


# ---- signer registry ----------------------------------------------------------------------------------------------

def validate_registry(doc):
    where = "signer registry"
    fields(doc, ("record_version", "registry_id", "serial", "supersedes_sha256", "issued_utc", "owner_fingerprint",
                 "test_only", "signers", "revoked"), where)
    if doc["record_version"] != REGISTRY_VERSION:
        raise KitError(f"{where}.record_version: must be {REGISTRY_VERSION}")
    safe_id(doc["registry_id"], f"{where}.registry_id")
    int_range(doc["serial"], 1, 10**6, f"{where}.serial")
    if doc["serial"] == 1:
        if doc["supersedes_sha256"] is not None:
            raise KitError(f"{where}.supersedes_sha256: the first registry supersedes nothing")
    else:
        hex64(doc["supersedes_sha256"], f"{where}.supersedes_sha256")
    utc(doc["issued_utc"], f"{where}.issued_utc")
    nonempty_str(doc["owner_fingerprint"], f"{where}.owner_fingerprint", S.FINGERPRINT)
    test = is_type(doc["test_only"], bool, f"{where}.test_only")
    if type(doc["signers"]) is not list or not doc["signers"]:
        raise KitError(f"{where}.signers: must be a non-empty list")
    principals, people, fps = set(), set(), set()
    for i, s in enumerate(doc["signers"]):
        w = f"{where}.signers[{i}]"
        fields(s, ("principal", "person_ref", "roles", "public_key", "key_fingerprint"), w)
        _principal(s["principal"], test, f"{w}.principal")
        nonempty_str(s["person_ref"], f"{w}.person_ref")
        roles = s["roles"]
        if type(roles) is not list or not roles or len(set(roles)) != len(roles) or \
                not all(r in S.ROLES for r in roles):
            raise KitError(f"{w}.roles: a non-empty list of distinct roles from {list(S.ROLES)}")
        fp = _key(s, w)
        if s["principal"] in principals or s["person_ref"] in people:
            raise KitError(f"{w}: each person has exactly one principal and one entry")
        if fp in fps or fp == doc["owner_fingerprint"]:
            raise KitError(f"{w}: signing keys are never shared (with another signer or the product owner)")
        principals.add(s["principal"])
        people.add(s["person_ref"])
        fps.add(fp)
    if type(doc["revoked"]) is not list:
        raise KitError(f"{where}.revoked: must be a list")
    seen = set()
    for i, r in enumerate(doc["revoked"]):
        w = f"{where}.revoked[{i}]"
        fields(r, ("public_key", "key_fingerprint", "revoked_utc", "reason"), w)
        fp = _key(r, w)
        utc(r["revoked_utc"], f"{w}.revoked_utc")
        nonempty_str(r["reason"], f"{w}.reason")
        if fp in fps:
            raise KitError(f"{w}: a revoked key is still listed as a signer")
        if fp == doc["owner_fingerprint"]:
            raise KitError(f"{w}: the owner key is revoked; a new trust root is needed")
        if fp in seen:
            raise KitError(f"{w}: duplicate revocation")
        seen.add(fp)
    return doc


def load_registry_chain(trust_root, items):
    """``items``: ``[(bytes, signature)]`` oldest first. The first is the registry the appointments bind; each later
    one must supersede the one before it (same identifier, next serial, previous digest) and keep every earlier
    revocation. Revocations in the newest registry apply to everything verified against the chain."""
    if not items:
        raise KitError("no signer registry")
    chain = []
    for n, (data, sig) in enumerate(items):
        doc = validate_registry(strict_json(data, "signer registry"))
        if doc["owner_fingerprint"] != trust_root["key_fingerprint"] or doc["test_only"] != trust_root["test_only"]:
            raise KitError("signer registry is not for this trust root")
        verify_signature(data, sig, trust_root["owner_principal"], NAMESPACES["registry"], trust_root["public_key"])
        if chain:
            prev, prev_sha = chain[-1]
            if (doc["registry_id"], doc["serial"], doc["supersedes_sha256"]) != \
                    (prev["registry_id"], prev["serial"] + 1, prev_sha) or doc["issued_utc"] < prev["issued_utc"]:
                raise KitError(f"signer registry chain broken at item {n + 1} (rollback, gap or fork)")
            dropped = {r["key_fingerprint"] for r in prev["revoked"]} - {r["key_fingerprint"] for r in doc["revoked"]}
            if dropped:
                raise KitError(f"signer registry withdraws a revocation: {sorted(dropped)}")
        chain.append((doc, sha256(data)))
    bound, current = chain[0], chain[-1]
    return {"registry_id": bound[0]["registry_id"], "bound": bound[0], "bound_sha256": bound[1],
            "current_serial": current[0]["serial"], "current_sha256": current[1],
            "revoked": {r["key_fingerprint"]: r["public_key"] for r in current[0]["revoked"]},
            "current_keys": {s["key_fingerprint"] for s in current[0]["signers"]}}


def registered(chain, principal, role):
    """The bound registry's entry for ``principal`` acting as ``role``; refused if absent or revoked since."""
    entry = next((s for s in chain["bound"]["signers"] if s["principal"] == principal), None)
    if entry is None or role not in entry["roles"]:
        raise KitError(f"{principal} is not registered for {role}")
    if entry["key_fingerprint"] in chain["revoked"]:
        raise KitError(f"{principal}'s key {entry['key_fingerprint']} is revoked")
    return entry


# ---- custody context ----------------------------------------------------------------------------------------------

def custody(trust_root_path, owner_fingerprint, registry_paths, candidate_commit, toolkit_manifest_sha256,
            allow_test=False):
    """Everything the gate needs to authenticate appointments and declarations, already verified."""
    root = load_trust_root(trust_root_path, owner_fingerprint, allow_test)
    chain = load_registry_chain(root, [read_signed(p, "signer registry") for p in registry_paths or []])
    return {"trust_root": root, "chain": chain, "candidate_commit": candidate_commit,
            "toolkit_manifest_sha256": toolkit_manifest_sha256}


def verify_appointments(ctx, data, sig):
    root, chain = ctx["trust_root"], ctx["chain"]
    doc = S.validate_appointments(strict_json(data, "appointments"))
    signed = verify_signature(data, sig, root["owner_principal"], NAMESPACES["appointments"], root["public_key"])
    problems = []
    expect = {"owner_fingerprint": root["key_fingerprint"], "registry_id": chain["registry_id"],
              "registry_sha256": chain["bound_sha256"], "protocol": PROTOCOL,
              "candidate_commit": ctx["candidate_commit"], "toolkit_manifest_sha256": ctx["toolkit_manifest_sha256"],
              "test_only": root["test_only"]}
    for k, v in expect.items():
        if doc[k] != v:
            problems.append(f"appointments are bound to a different {k}")
    if doc["recorded_utc"] < chain["bound"]["issued_utc"]:
        problems.append("appointments predate the signer registry they bind")
    if now_utc() > doc["expires_utc"]:
        problems.append("appointments have expired")
    for role in S.ROLES:
        r = doc["roles"][role]
        try:
            entry = registered(chain, r["principal"], role)
        except KitError as exc:
            problems.append(f"{role}: {exc}")
            continue
        if (entry["key_fingerprint"], entry["person_ref"]) != (r["key_fingerprint"], r["person_ref"]):
            problems.append(f"{role}: principal, person and key differ from the signer registry")
    if problems:
        raise KitError("appointments refused: " + "; ".join(problems))
    return doc, signed


def verify_declaration(ctx, appointments, role, data, sig):
    r = appointments["roles"][role]
    entry = registered(ctx["chain"], r["principal"], role)
    signed = verify_signature(data, sig, r["principal"], NAMESPACES["declaration"], entry["public_key"],
                              ctx["chain"]["revoked"].values())
    d = S.validate_declaration(strict_json(data, f"{role} declaration"))
    expect = {"role": role, "person_ref": r["person_ref"], "principal": r["principal"],
              "key_fingerprint": r["key_fingerprint"], "protocol": PROTOCOL,
              "candidate_commit": ctx["candidate_commit"], "test_only": ctx["trust_root"]["test_only"]}
    wrong = sorted(k for k, v in expect.items() if d[k] != v)
    if wrong:
        raise KitError(f"{role}: declaration is bound to a different {', '.join(wrong)}")
    return d, signed


def summary(ctx, appointments):
    """The JSON-safe part of a verified custody context that later steps (anchors at release) need."""
    chain = ctx["chain"]
    cust = registered(chain, appointments["roles"]["truth_custodian"]["principal"], "truth_custodian")
    return {"owner_fingerprint": ctx["trust_root"]["key_fingerprint"], "test_only": ctx["trust_root"]["test_only"],
            "registry_id": chain["registry_id"], "registry_bound_sha256": chain["bound_sha256"],
            "registry_current_serial": chain["current_serial"], "registry_current_sha256": chain["current_sha256"],
            "revoked_keys": sorted(chain["revoked"].values()),
            "custodian": {"principal": cust["principal"], "public_key": cust["public_key"],
                          "key_fingerprint": cust["key_fingerprint"],
                          "rotated_out": cust["key_fingerprint"] not in chain["current_keys"]}}


# ---- anchors ------------------------------------------------------------------------------------------------------

def make_signed_anchor_body(anchor, seal):
    """The ca-pk-anchor/0.2 document for an independent seal: the 0.1 anchor plus its bindings. The custodian
    signs the file's bytes on the custodian's own machine."""
    return S.validate_anchor(dict(anchor, anchor_version=S.ANCHOR_SIGNED_VERSION, seal_sha256=seal["seal_sha256"],
                                  candidate_commit=seal["candidate_commit"],
                                  toolkit_manifest_sha256=seal["toolkit_manifest_sha256"], protocol=PROTOCOL,
                                  appointments_sha256=seal["appointments_sha256"]))


def verify_anchors(custody_summary, seal, items):
    """Authenticate every anchor for an independent seal: custodian's signature, and bound to this seal."""
    if not items:
        raise KitError("no custodian anchors")
    cust = custody_summary["custodian"]
    docs, report = [], []
    for data, sig in items:
        signed = verify_signature(data, sig, cust["principal"], NAMESPACES["anchor"], cust["public_key"],
                                  custody_summary["revoked_keys"])
        a = S.validate_anchor(strict_json(data, "anchor"))
        if a["anchor_version"] != S.ANCHOR_SIGNED_VERSION:
            raise KitError("independent mode needs signed, seal-bound anchors (ca-pk-anchor/0.2)")
        expect = {"seal_sha256": seal["seal_sha256"], "candidate_commit": seal["candidate_commit"],
                  "toolkit_manifest_sha256": seal["toolkit_manifest_sha256"], "protocol": PROTOCOL,
                  "appointments_sha256": seal["appointments_sha256"], "custodian_ref": cust["principal"]}
        wrong = sorted(k for k, v in expect.items() if a[k] != v)
        if wrong:
            raise KitError(f"anchor at seq {a['seq']} is bound to a different {', '.join(wrong)} (replayed?)")
        docs.append(a)
        report.append(signed)
    if len({sha256(canonical(a)) for a in docs}) != len(docs):
        raise KitError("duplicate custodian anchor")
    return docs, {"anchors_authenticated": True, "custodian_principal": cust["principal"],
                  "custodian_key": cust["key_fingerprint"], "seal_sha256": seal["seal_sha256"],
                  "anchor_digests": sorted(sha256(canonical(a)) for a in docs), "signatures": report}
