"""CA-MS-04 E-1 tool execution (owner GO of 2026-12-11, "restricted licence exception and DeepSeek follow-up", C).

Runs in the disposable runners of the scratch workflow only, on synthetic fixtures only. Every subcommand reads
the decision that ``evaluate.py gate`` wrote for its tool and **refuses to execute anything the gate did not
permit** (exit 3). Nothing here scans a real repository history, a customer image or a real credential; no
signing key leaves the temporary directory it was made in, and nothing is published.

* ``advisory`` (AT-23, pip-audit or OSV-Scanner): a vulnerable and a clean synthetic requirements fixture, the
  advisory source made unreachable (proxy to a closed local port) and a malformed fixture. Each result becomes a
  ``ca-advisory-evidence/0.1`` document, classified by ``tools/supply_chain/evidence.py``; an unreachable source
  or a failed scan must never be classified as a clean scan.
* ``secrets`` (AT-24, Gitleaks): a synthetic Git repository in which a runtime-generated fake token is committed
  and then removed, a clean repository, and a directory that is not a repository. Only rule, commit and file are
  reported; the value is never printed (the run checks that it appears in no output, without printing it).
* ``sign`` (AT-25, Cosign offline): ephemeral key pairs in a temporary directory, the synthetic artifact's
  provenance record (which binds artifact and SBOM digests) signed and verified with no transparency log, no
  signing service and no OIDC, optionally inside a network namespace with no interfaces. Negative cases:
  altered artifact, altered SBOM, altered record, wrong signer, invalid signature, missing signature.
* ``sbom`` (TR-05, Syft): SBOMs of the digest-pinned PostgreSQL image already used by CI and of the source tree,
  compared with ``supply-chain/sbom.cdx.json``.
"""

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import secrets
import shutil
import string
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tools" / "supply_chain"))

import evidence as EV  # noqa: E402

PERMITTED = ("execution_permitted", "evaluation_permitted_under_exception")
DEAD_PROXY = "http://127.0.0.1:9"  # discard port, nothing listens: the advisory source is unreachable

FIXTURES = {
    # Old releases with published advisories (synthetic inventory; nothing is installed).
    "vulnerable": "requests==2.19.1\nurllib3==1.24.1\njinja2==2.10\n",
    # A release with no published advisory at the time of writing; whatever the source says is recorded.
    "clean": "sortedcontainers==2.4.0\n",
    "malformed": "this line === is not a requirement ((\n",
}


class Refused(SystemExit):
    pass


def gated(gate_file, tool):
    """The gate's record for ``tool``; refuses (exit 3) unless execution was permitted."""
    record = json.loads(Path(gate_file).read_text(encoding="utf-8")).get(tool)
    if not record or record.get("decision") not in PERMITTED or not record.get("binary"):
        print(json.dumps({"tool": tool, "executed": False,
                          "reason": "the evaluation gate did not permit execution",
                          "decision": (record or {}).get("decision")}))
        raise Refused(3)
    print(f"gate: {tool} {record['version']} {record['decision']} (integrity {record.get('integrity')})",
          file=sys.stderr)
    return record


def run(argv, env=None, cwd=None, timeout=300):
    full = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": os.environ.get("HOME", "/tmp"),
            "LANG": "C.UTF-8"}
    full.update(env or {})
    return subprocess.run(argv, capture_output=True, env=full, cwd=cwd, timeout=timeout)


def now_iso():
    return dt.datetime.now(dt.timezone.utc).isoformat()


# ------------------------------------------------------------------------------------------------ AT-23

def _pip_audit(binary, fixture, env):
    # A fresh cache per case: pip-audit caches advisory responses, so a cached answer must not stand in for an
    # unreachable source (first scratch run: the "unavailable" case was answered from the previous case's cache).
    cache = fixture.with_suffix(".cache")
    done = run([binary, "--disable-pip", "--no-deps", "-r", str(fixture), "-f", "json", "--progress-spinner",
                "off", "--cache-dir", str(cache)], env=env)
    try:
        doc = json.loads(done.stdout)
        deps = doc["dependencies"]
    except (ValueError, KeyError, TypeError):
        return None, done
    findings = [{"id": v["id"], "package": d["name"], "version": d.get("version")}
                for d in deps for v in d.get("vulns", [])]
    skipped = [d["name"] for d in deps if d.get("skip_reason")]
    return {"findings": findings, "skipped": skipped}, done


def _osv(binary, fixture, env):
    done = run([binary, "scan", "source", "--format", "json", f"--lockfile=requirements.txt:{fixture}"], env=env)
    if done.returncode not in (0, 1):  # 1: vulnerabilities found; 127 error; 128 no packages
        return None, done
    try:
        doc = json.loads(done.stdout)
    except ValueError:
        return None, done
    findings = [{"id": v["id"], "package": p["package"]["name"], "version": p["package"].get("version")}
                for r in doc.get("results", []) for p in r.get("packages", []) for v in p.get("vulnerabilities", [])]
    return {"findings": findings, "skipped": []}, done


UNAVAILABLE_MARKERS = ("ProxyError", "ConnectionError", "Max retries", "connection refused", "Connection refused",
                       "proxyconnect", "dial tcp", "Failed to establish", "NewConnectionError")


def advisory(args):
    record = gated(args.gate, args.tool)
    scan = _pip_audit if args.tool == "pip-audit" else _osv
    expected = {"vulnerable": "findings", "clean": EV.PASS_STATUS, "unavailable": "scan_unavailable",
                "malformed": "scan_failed"}
    results, ok = {}, True
    with tempfile.TemporaryDirectory(prefix="ca-at23-") as d:
        for case in ("vulnerable", "clean", "unavailable", "malformed"):
            fixture = Path(d) / f"{case}-requirements.txt"
            fixture.write_text(FIXTURES["vulnerable" if case == "unavailable" else case], encoding="ascii")
            env = {"HTTPS_PROXY": DEAD_PROXY, "HTTP_PROXY": DEAD_PROXY, "https_proxy": DEAD_PROXY,
                   "http_proxy": DEAD_PROXY} if case == "unavailable" else {}
            parsed, done = scan(record["binary"], fixture, env)
            stderr = done.stderr.decode("utf-8", "replace")
            if parsed is None:
                state = "unavailable" if any(m in stderr for m in UNAVAILABLE_MARKERS) else "failed"
                findings = []
            else:
                state, findings = "completed", parsed["findings"]
            digest = EV.sha256(fixture.read_bytes())
            doc = {"schema": EV.ADVISORY_SCHEMA, "tool": args.tool, "tool_version": record["version"],
                   "scan_state": state, "scanned_at": now_iso(), "inventory_digest": digest, "findings": findings}
            status = EV.advisory_status(doc, digest, dt.datetime.now(dt.timezone.utc))
            passed = status["status"] == expected[case]
            ok &= passed
            results[case] = {"exit": done.returncode, "scan_state": state, "classified": status,
                             "expected": expected[case], "as_expected": passed,
                             "stderr_tail": stderr[-300:] if parsed is None else ""}
            print(f"AT-23 {args.tool} {case}: exit {done.returncode}, state {state}, classified "
                  f"{status['status']} ({'as expected' if passed else 'NOT as expected: ' + expected[case]})"
                  + (f", ids {status.get('ids')}" if status.get("ids") else ""))
    _write(args.out, {"tool": args.tool, "version": record["version"], "cases": results, "all_as_expected": ok})
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ AT-24

def _git(repo, *argv):
    env = {"GIT_AUTHOR_NAME": "Synthetic", "GIT_AUTHOR_EMAIL": "synthetic@example.invalid",
           "GIT_COMMITTER_NAME": "Synthetic", "GIT_COMMITTER_EMAIL": "synthetic@example.invalid",
           "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    done = run(["git", "-C", str(repo), *argv], env=env)
    if done.returncode:
        raise RuntimeError(f"git {argv[0]} failed")
    return done.stdout.decode().strip()


def secrets_scan(args):
    record = gated(args.gate, "gitleaks")
    alphabet = string.ascii_letters + string.digits
    token = "ghp_" + "".join(secrets.choice(alphabet) for _ in range(36))  # fake, generated now, never printed
    results, ok, outputs = {}, True, []
    with tempfile.TemporaryDirectory(prefix="ca-at24-") as d:
        leaky, clean, plain = Path(d) / "leaky", Path(d) / "clean", Path(d) / "not-a-repo"
        for repo in (leaky, clean):
            repo.mkdir()
            _git(repo, "init", "-q", "-b", "main")
            (repo / "README.md").write_text("synthetic repository\n", encoding="ascii")
            _git(repo, "add", "README.md")
            _git(repo, "commit", "-q", "-m", "initial")
        (leaky / "config.env").write_text(f"GITHUB_TOKEN={token}\n", encoding="ascii")
        _git(leaky, "add", "config.env")
        _git(leaky, "commit", "-q", "-m", "add configuration")
        introduced = _git(leaky, "rev-parse", "HEAD")
        _git(leaky, "rm", "-q", "config.env")
        _git(leaky, "commit", "-q", "-m", "remove configuration")
        plain.mkdir()
        cases = {"secret_in_history": (leaky, "findings"), "clean_history": (clean, "clean"),
                 "not_a_repository": (plain, "failed")}
        for case, (target, expected) in cases.items():
            report = Path(d) / f"{case}.json"
            done = run([record["binary"], "git", str(target), "--redact", "--no-banner", "--exit-code", "2",
                        "--report-format", "json", "--report-path", str(report), "--log-level", "info"])
            outputs += [done.stdout, done.stderr]
            # Gitleaks exits 0 ("no leaks") for a directory that is not a repository (first scratch run). So a
            # clean result also needs Gitleaks to report scanning every commit Git itself counts.
            history = run(["git", "-C", str(target), "rev-list", "--all", "--count"])
            commits = int(history.stdout) if history.returncode == 0 else None
            scanned = re.search(rb"(\d+) commits scanned", done.stdout + done.stderr)
            scanned = int(scanned.group(1)) if scanned else None
            if done.returncode == 2:
                text = report.read_bytes()
                outputs.append(text)
                leaks = json.loads(text)
                state = "findings"
                found = [{"rule": x.get("RuleID"), "commit": x.get("Commit", "")[:12], "file": x.get("File")}
                         for x in leaks]
            elif done.returncode == 0 and commits and scanned == commits:
                state, found = "clean", []
            else:
                state, found = "failed", []
            passed = state == expected
            if case == "secret_in_history":
                passed &= any(f["commit"] == introduced[:12] and f["file"] == "config.env" for f in found)
            ok &= passed
            results[case] = {"exit": done.returncode, "state": state, "expected": expected, "as_expected": passed,
                             "findings": found, "git_commits": commits, "gitleaks_commits_scanned": scanned}
            print(f"AT-24 gitleaks {case}: exit {done.returncode}, commits {commits}, scanned {scanned}, {state}, "
                  f"findings {found} "
                  f"({'as expected' if passed else 'NOT as expected: ' + expected})")
    leaked = any(token.encode() in blob for blob in outputs)
    ok &= not leaked
    print(f"AT-24 the generated token value appears in gitleaks output or report: {leaked} (value not printed)")
    _write(args.out, {"tool": "gitleaks", "version": record["version"], "identity": record.get("identity"),
                      "cases": results, "token_value_in_output": leaked, "all_as_expected": ok})
    return 0 if ok else 1


# ------------------------------------------------------------------------------------------------ AT-25

def statement(record):
    return json.dumps(record, sort_keys=True, separators=(",", ":")).encode()


def key_fingerprint(public_pem):
    return "sha256:" + hashlib.sha256(public_pem.strip()).hexdigest()


class Cosign:
    def __init__(self, binary, workdir, netns):
        self.binary, self.workdir, self.netns = binary, Path(workdir), netns
        self.password = secrets.token_urlsafe(24)  # ephemeral, only in this process's memory and child env

    def __call__(self, *argv):
        prefix = []
        if self.netns:  # a new network namespace has no usable interface: the step must work offline
            # sudo resets the environment: keep only the variables cosign needs (the password stays out of argv)
            prefix = ["sudo", "-n", "--preserve-env=COSIGN_PASSWORD,COSIGN_YES,HOME,TUF_ROOT,PATH,LANG", "unshare",
                      "--net", "--", "setpriv", f"--reuid={os.getuid()}",
                      f"--regid={os.getgid()}", "--init-groups", "--"]
        return run(prefix + [self.binary, *argv], cwd=self.workdir,
                   env={"COSIGN_PASSWORD": self.password, "COSIGN_YES": "true", "HOME": str(self.workdir),
                        "TUF_ROOT": str(self.workdir / "tuf")})

    def keypair(self, name):
        directory = self.workdir / name
        directory.mkdir()
        done = run([self.binary, "generate-key-pair"], cwd=directory,
                   env={"COSIGN_PASSWORD": self.password, "HOME": str(self.workdir)})
        if done.returncode:
            raise RuntimeError("cosign generate-key-pair failed: " + done.stderr.decode("utf-8", "replace")[-300:])
        return directory / "cosign.key", directory / "cosign.pub"

    def sign(self, key, blob):
        out = blob.with_suffix(".bundle")
        done = self("sign-blob", "--key", str(key), "--tlog-upload=false", "--use-signing-config=false",
                    "--bundle", str(out), str(blob))
        return (out if done.returncode == 0 and out.exists() else None), done

    def verifies(self, public, blob, bundle):
        done = self("verify-blob", "--key", str(public), "--bundle", str(bundle), "--insecure-ignore-tlog=true",
                    "--use-signed-timestamps=false", str(blob))
        return done.returncode == 0, done


def verify_signed(cosign, artifact, record, sbom, bundle, trusted_public, workdir):
    """Problems; empty means artifact, SBOM and record match and the trusted key signed this exact record."""
    problems = [p for p in EV.verify(artifact, record, sbom) if "unsigned" not in p and "claims a signature" not in p]
    if bundle is None:
        return problems + ["a signature is required and none was supplied; rejected"]
    blob = Path(workdir) / f"verify-{secrets.token_hex(4)}.json"
    blob.write_bytes(statement(record))
    ok, done = cosign.verifies(trusted_public, blob, bundle)
    if not ok:
        problems.append("the signature does not verify for the trusted signer over this record; rejected")
    return problems


def sign_eval(args):
    gate_record = gated(args.gate, "cosign")
    artifact_bytes = EV.build_artifact(ROOT)
    sbom = (ROOT / "supply-chain" / "sbom.cdx.json").read_bytes()
    commit = run(["git", "-C", str(ROOT), "rev-parse", "HEAD"]).stdout.decode().strip()
    record = EV.provenance(ROOT, artifact_bytes, commit)
    record["signature"] = {"status": "signed-evaluation", "tool": f"cosign {gate_record['version']}",
                           "note": "synthetic evaluation signature with an ephemeral key; not release provenance"}
    record["claims"] = ["synthetic internal engineering artifact", "not released",
                        "signed synthetic evaluation artifact (ephemeral key), not production-release provenance"]
    results, ok = {}, True
    with tempfile.TemporaryDirectory(prefix="ca-at25-") as d:
        os.chmod(d, 0o700)
        cosign = Cosign(gate_record["binary"], d, args.offline_netns)
        key_a, pub_a = cosign.keypair("signer-a")
        key_b, pub_b = cosign.keypair("signer-b")
        # The verifier's trust is supplied independently of anything that travels with the signature: the
        # fingerprint of signer A's public key, recorded when the key was made, selects the key to verify with.
        trusted = {key_fingerprint(pub_a.read_bytes()): pub_a}
        trusted_public = trusted[key_fingerprint(pub_a.read_bytes())]
        blob = Path(d) / "provenance.json"
        blob.write_bytes(statement(record))
        bundle, done = cosign.sign(key_a, blob)
        results["sign"] = {"exit": done.returncode, "bundle": bundle is not None, "offline_netns": args.offline_netns,
                           "stderr_tail": done.stderr.decode("utf-8", "replace")[-300:] if bundle is None else ""}
        if bundle is None:
            print("AT-25 cosign sign-blob failed: " + results["sign"]["stderr_tail"])
            _write(args.out, {"tool": "cosign", "version": gate_record["version"], "results": results,
                              "all_as_expected": False})
            return 1
        blob_b = Path(d) / "provenance-b.json"
        blob_b.write_bytes(statement(record))
        bundle_b, _ = cosign.sign(key_b, blob_b)  # the same record, signed by an untrusted key
        bad = Path(d) / "invalid.bundle"
        doc = json.loads(bundle.read_text(encoding="utf-8"))
        _corrupt_signature(doc)
        bad.write_text(json.dumps(doc), encoding="utf-8")
        altered_record = dict(record, source_commit="0" * 40)
        cases = {
            "valid": (artifact_bytes, record, sbom, bundle, True),
            "altered_artifact": (artifact_bytes + b"\0", record, sbom, bundle, False),
            "altered_sbom": (artifact_bytes, record, sbom + b" ", bundle, False),
            "altered_record": (artifact_bytes, altered_record, sbom, bundle, False),
            "wrong_signer": (artifact_bytes, record, sbom, bundle_b, False),
            "invalid_signature": (artifact_bytes, record, sbom, bad, False),
            "missing_signature": (artifact_bytes, record, sbom, None, False),
        }
        for case, (art, rec, sb, bun, accept) in cases.items():
            problems = verify_signed(cosign, art, rec, sb, bun, trusted_public, d)
            passed = (not problems) == accept
            ok &= passed
            results[case] = {"accepted": not problems, "expected_accept": accept, "as_expected": passed,
                             "problems": problems}
            print(f"AT-25 cosign {case}: {'accepted' if not problems else 'rejected'} "
                  f"({'as expected' if passed else 'NOT as expected'}) {problems}")
        private_left = [str(p) for p in Path(d).rglob("cosign.key")]
    results["private_keys_removed_with_temporary_directory"] = not any(os.path.exists(p) for p in private_left)
    _write(args.out, {"tool": "cosign", "version": gate_record["version"], "results": results,
                      "artifact_digest": record["artifact"]["digest"], "sbom_digest": record["sbom"]["digest"],
                      "all_as_expected": ok})
    return 0 if ok else 1


def _corrupt_signature(doc):
    """Flip one bit of the signature inside a Sigstore bundle (new or old layout)."""
    holder = doc.get("messageSignature") or doc.get("dsseEnvelope", {}).get("signatures", [{}])[0]
    key = "signature" if "signature" in holder else "sig"
    raw = bytearray(base64.b64decode(holder[key]))
    raw[len(raw) // 2] ^= 0x01
    holder[key] = base64.b64encode(bytes(raw)).decode("ascii")


# ------------------------------------------------------------------------------------------------ TR-05

def sbom(args):
    record = gated(args.gate, "syft")
    reference = json.loads((ROOT / "supply-chain" / "sbom.cdx.json").read_text(encoding="utf-8"))
    ref_names = {c.get("name") for c in reference.get("components", [])}
    out = {}
    for label, source in (("image", args.image), ("source", f"dir:{ROOT}")):
        done = run([record["binary"], "scan", source, "-o", "cyclonedx-json", "-q"], timeout=900)
        if done.returncode:
            out[label] = {"exit": done.returncode, "stderr_tail": done.stderr.decode("utf-8", "replace")[-300:]}
            continue
        doc = json.loads(done.stdout)
        names = {c.get("name") for c in doc.get("components", [])}
        out[label] = {"components": len(doc.get("components", [])), "sha256": hashlib.sha256(done.stdout).hexdigest(),
                      "in_reference": len(names & ref_names), "not_in_reference": len(names - ref_names)}
        print(f"TR-05 syft {label} {source}: {out[label]}")
    out["reference_components"] = len(ref_names)
    _write(args.out, {"tool": "syft", "version": record["version"], "results": out})
    return 0 if all("components" in v for k, v in out.items() if isinstance(v, dict)) else 1


def _write(path, doc):
    if path:
        Path(path).write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("advisory")
    a.add_argument("--tool", choices=("pip-audit", "osv-scanner"), required=True)
    s = sub.add_parser("secrets")
    g = sub.add_parser("sign")
    g.add_argument("--offline-netns", action="store_true")
    b = sub.add_parser("sbom")
    b.add_argument("--image", required=True)
    for p in (a, s, g, b):
        p.add_argument("--gate", required=True)
        p.add_argument("--out")
    args = parser.parse_args(argv)
    try:
        return {"advisory": advisory, "secrets": secrets_scan, "sign": sign_eval, "sbom": sbom}[args.command](args)
    except Refused as exc:
        return exc.code


if __name__ == "__main__":
    sys.exit(main())
