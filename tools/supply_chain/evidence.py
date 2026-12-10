"""CA-MS-04 P9/P10 supply-chain evidence (repository tooling; standard library only; synthetic only).

advisory   evaluate advisory-scan evidence (format ``ca-advisory-evidence/0.1``) against the current inventory.
           Statuses: ``no_evidence``, ``unreadable``, ``scan_unavailable``, ``scan_failed``, ``stale``,
           ``inventory_mismatch``, ``findings``, ``no_known_findings_in_scanned_scope``. Only the last exits 0,
           and even it is not called "clean": a scanner sees only its own database and scope. Until pip-audit
           or OSV-Scanner receive version-specific dispositions (TR-03), evidence exists only as local
           synthetic fixtures; no scanner runs and no network endpoint is contacted.
build      write a deterministic synthetic source artifact (uncompressed tar of ``src/cloud_autopsy``, sorted
           entries, fixed metadata) and its provenance record ``ca-build-provenance/0.1``: source commit,
           inventory and SBOM digests, tool and environment versions, configuration, artifact digest, and a
           signature block that says ``unsigned`` (signing evaluation, TR-06, awaits a version disposition).
verify     recompute an artifact against its provenance record; a modified artifact, a record for another
           artifact, or a record that claims a signature this tool cannot verify is rejected.

A source artifact and its SBOM are not an image SBOM (TR-05) and not signed provenance; nothing here
publishes anything.
"""

import argparse
import datetime as dt
import hashlib
import io
import json
import platform
import sys
import tarfile
from pathlib import Path

ADVISORY_SCHEMA = "ca-advisory-evidence/0.1"
PROVENANCE_SCHEMA = "ca-build-provenance/0.1"
MAX_AGE_DAYS = 7
SOURCE_DATE_EPOCH = 0
PASS_STATUS = "no_known_findings_in_scanned_scope"


def sha256(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def inventory_digest(root):
    return sha256((Path(root) / "supply-chain" / "dependency-inventory.json").read_bytes().replace(b"\r\n", b"\n"))


def advisory_status(evidence, current_inventory_digest, now, max_age_days=MAX_AGE_DAYS):
    """Classify advisory evidence. ``evidence`` is the parsed document or None (missing)."""
    if evidence is None:
        return {"status": "no_evidence"}
    if not isinstance(evidence, dict) or evidence.get("schema") != ADVISORY_SCHEMA:
        return {"status": "unreadable"}
    state = evidence.get("scan_state")
    if state == "unavailable":
        return {"status": "scan_unavailable", "tool": evidence.get("tool")}
    if state != "completed":
        return {"status": "scan_failed", "tool": evidence.get("tool")}
    try:
        scanned = dt.datetime.fromisoformat(evidence["scanned_at"])
        if scanned.tzinfo is None:
            raise ValueError("naive time")
    except (KeyError, TypeError, ValueError):
        return {"status": "unreadable"}
    if now - scanned > dt.timedelta(days=max_age_days) or scanned > now + dt.timedelta(minutes=5):
        return {"status": "stale", "scanned_at": evidence["scanned_at"]}
    if evidence.get("inventory_digest") != current_inventory_digest:
        return {"status": "inventory_mismatch"}
    findings = evidence.get("findings")
    if not isinstance(findings, list):
        return {"status": "unreadable"}
    if findings:
        return {"status": "findings", "count": len(findings),
                "ids": sorted(str(f.get("id")) for f in findings if isinstance(f, dict))}
    return {"status": PASS_STATUS, "tool": evidence.get("tool"), "tool_version": evidence.get("tool_version")}


def _members(root):
    base = Path(root) / "src" / "cloud_autopsy"
    files = [p for p in base.rglob("*") if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    # Order by the POSIX path string (byte order), not by Path objects, which compare case-insensitively on
    # Windows: the same tree must give the same bytes on every host.
    named = sorted((p.relative_to(Path(root)).as_posix(), p) for p in files)
    return [(name, p.read_bytes().replace(b"\r\n", b"\n")) for name, p in named]


def build_artifact(root):
    """Deterministic bytes: same tree in, same bytes out, on any host and at any time."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for name, data in _members(root):
            info = tarfile.TarInfo(name)
            info.size, info.mtime, info.mode = len(data), SOURCE_DATE_EPOCH, 0o644
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            tar.addfile(info, io.BytesIO(data))
    return out.getvalue()


def provenance(root, artifact, source_commit, config=None):
    root = Path(root)
    return {
        "schema": PROVENANCE_SCHEMA,
        "artifact": {"name": "cloud-autopsy-src-synthetic.tar", "digest": sha256(artifact), "size": len(artifact)},
        "source_commit": source_commit,
        "inventory_digest": inventory_digest(root),
        "sbom": {"kind": "source_inventory_cyclonedx", "path": "supply-chain/sbom.cdx.json",
                 "digest": sha256((root / "supply-chain" / "sbom.cdx.json").read_bytes().replace(b"\r\n", b"\n"))},
        "builder": {"tool": "tools/supply_chain/evidence.py", "python": platform.python_version(),
                    "implementation": platform.python_implementation(), "system": platform.system(),
                    "tarfile_format": "ustar", "source_date_epoch": SOURCE_DATE_EPOCH},
        "configuration": dict(config or {}),
        "signature": {"status": "unsigned", "reason": "signing evaluation (TR-06) awaits a version disposition"},
        "claims": ["synthetic internal engineering artifact", "not released", "not signed provenance"],
    }


def verify(artifact, record, sbom=None, require_signature=False):
    """Return the list of problems; empty means the artifact (and the SBOM, when given) match the unsigned
    record. With ``require_signature`` an unsigned record is refused too: this tool verifies no signature, so
    nothing passes until a signing tool is admitted (TR-06)."""
    problems = []
    if not isinstance(record, dict) or record.get("schema") != PROVENANCE_SCHEMA:
        return ["provenance record has an unknown schema"]
    if record.get("artifact", {}).get("digest") != sha256(artifact):
        problems.append("artifact digest does not match the provenance record")
    if record.get("artifact", {}).get("size") != len(artifact):
        problems.append("artifact size does not match the provenance record")
    if sbom is not None and record.get("sbom", {}).get("digest") != sha256(sbom.replace(b"\r\n", b"\n")):
        problems.append("SBOM digest does not match the provenance record")
    if record.get("signature", {}).get("status") != "unsigned":
        problems.append("the record claims a signature, which this tool cannot verify; rejected")
    elif require_signature:
        problems.append("a signature is required and the record is unsigned; rejected")
    return problems


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--root", default=str(Path(__file__).resolve().parents[2]))
    sub = parser.add_subparsers(dest="command", required=True)
    adv = sub.add_parser("advisory")
    adv.add_argument("--evidence")
    b = sub.add_parser("build")
    b.add_argument("--source-commit", required=True)
    b.add_argument("--out-dir", required=True)
    v = sub.add_parser("verify")
    v.add_argument("artifact")
    v.add_argument("record")
    v.add_argument("--sbom")
    v.add_argument("--require-signature", action="store_true")
    args = parser.parse_args(argv)
    if args.command == "advisory":
        doc = None
        if args.evidence and Path(args.evidence).is_file():
            try:
                doc = json.loads(Path(args.evidence).read_bytes())
            except ValueError:
                doc = {"schema": None}
        result = advisory_status(doc, inventory_digest(args.root), dt.datetime.now(dt.timezone.utc))
        print(json.dumps(result, sort_keys=True))
        return 0 if result["status"] == PASS_STATUS else 1
    if args.command == "build":
        out = Path(args.out_dir)
        out.mkdir(parents=True, exist_ok=True)
        artifact = build_artifact(args.root)
        record = provenance(args.root, artifact, args.source_commit)
        with open(out / record["artifact"]["name"], "xb") as fh:
            fh.write(artifact)
        with open(out / "provenance.json", "x", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, indent=2, sort_keys=True) + "\n")
        print(json.dumps({"artifact": record["artifact"], "sbom": record["sbom"]["digest"]}, sort_keys=True))
        return 0
    problems = verify(Path(args.artifact).read_bytes(), json.loads(Path(args.record).read_bytes()),
                      Path(args.sbom).read_bytes() if args.sbom else None, args.require_signature)
    print("\n".join(problems) if problems else "artifact matches its unsigned provenance record")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
