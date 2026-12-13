"""CA-MS-04 TR-06 alternative: offline signature policy over the synthetic artifact (evaluation only).

Cosign 3.1.6 was dispositioned for E-1 offline signing, but the tool-evaluation gate refuses to execute it
until the licensing reviewer rules on licences bundled in it (see the implementation record, section 10).
To show the signature *policy* of AT-25 without it, this module uses the runner's OpenSSL (TR-01,
acknowledged for test-only use) with an Ed25519 key pair generated per test in a temporary directory and
deleted afterwards. **This is not Cosign evidence, not signed provenance for any release, and no private key
is ever written outside that temporary directory.** Nothing is published and no transparency log is used.

The signed statement is the canonical JSON of the provenance record, which binds the artifact digest and the
source SBOM digest. A signature is accepted only if (1) the artifact and SBOM match the record, (2) the
signer's public-key fingerprint is in the caller's trusted list, and (3) OpenSSL verifies the signature.
"""

import base64
import hashlib
import json
import os
import subprocess
import tempfile
from pathlib import Path

import evidence as EV

SCHEMA = "ca-signature-evaluation/0.1"


def statement(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode()


def fingerprint(public_pem):
    der = subprocess.run(["openssl", "pkey", "-pubin", "-outform", "DER"], input=public_pem, capture_output=True,
                         check=True).stdout
    return "sha256:" + hashlib.sha256(der).hexdigest()


def generate_keypair(directory):
    """Ephemeral Ed25519 key pair in ``directory`` (the caller removes it); returns (private path, public PEM)."""
    private = Path(directory) / "ephemeral-ed25519.pem"
    subprocess.run(["openssl", "genpkey", "-algorithm", "ed25519", "-out", str(private)], check=True,
                   capture_output=True)
    os.chmod(private, 0o600)
    public = subprocess.run(["openssl", "pkey", "-in", str(private), "-pubout"], check=True,
                            capture_output=True).stdout
    return private, public


def sign(record, private_key_path, public_pem):
    with tempfile.TemporaryDirectory(prefix="ca-sign-") as d:
        message = Path(d) / "statement"
        message.write_bytes(statement(record))
        sig = subprocess.run(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey", str(private_key_path),
                              "-in", str(message)], check=True, capture_output=True).stdout
    return {"schema": SCHEMA, "algorithm": "ed25519", "signer": fingerprint(public_pem),
            "public_key": public_pem.decode("ascii"), "signature": base64.b64encode(sig).decode("ascii")}


def _openssl_verifies(record, envelope):
    with tempfile.TemporaryDirectory(prefix="ca-verify-") as d:
        (Path(d) / "statement").write_bytes(statement(record))
        (Path(d) / "public.pem").write_text(envelope["public_key"], encoding="ascii")
        try:
            (Path(d) / "sig").write_bytes(base64.b64decode(envelope["signature"], validate=True))
        except (ValueError, TypeError):
            return False
        done = subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey",
                               str(Path(d) / "public.pem"), "-in", str(Path(d) / "statement"),
                               "-sigfile", str(Path(d) / "sig")], capture_output=True)
        return done.returncode == 0


def verify(artifact, record, sbom, envelope, trusted_signers, require_signature=True):
    """Problems; empty means the artifact, SBOM and record match and a trusted signer signed the record."""
    problems = [p for p in EV.verify(artifact, record, sbom) if "unsigned" not in p]
    if envelope is None:
        if require_signature:
            problems.append("a signature is required and none was supplied; rejected")
        return problems
    if not isinstance(envelope, dict) or envelope.get("schema") != SCHEMA or envelope.get("algorithm") != "ed25519":
        return problems + ["signature envelope has an unknown format; rejected"]
    try:
        actual_signer = fingerprint(envelope["public_key"].encode("ascii"))
    except (subprocess.CalledProcessError, KeyError, UnicodeError, AttributeError):
        return problems + ["signature envelope carries no usable public key; rejected"]
    if actual_signer != envelope.get("signer") or actual_signer not in trusted_signers:
        problems.append("the signer is not trusted; rejected")
    elif not _openssl_verifies(record, envelope):
        problems.append("the signature does not verify over this provenance record; rejected")
    return problems
