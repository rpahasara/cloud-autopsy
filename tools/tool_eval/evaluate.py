"""CA-MS-04 E-1 tool evaluation gate (owner GO of 2026-12-11, section A). Standard library only.

Runs in the disposable runner of the scratch workflow ``ca-ms-04-tool-evaluation``, never in a required job.
Before any approved tool may be executed, for each tool in ``tools.json``:

1. download the exact release artifact from its official GitHub release URL (or resolve the exact PyPI
   distribution) and refuse it unless its SHA-256 equals the pinned value (``refused:integrity``);
2. list the components bundled in it: for a Go binary, the module list Go embeds in every binary (read here
   from the bytes, without executing anything); for a Python package, the resolved dependency closure
   (``pip install --dry-run --report``: nothing installed); for nsjail, the libraries the built binary links;
3. classify every component's licence against ``licences.json`` (deps.dev data, refreshed by hand) and the
   permitted list in ``tools.json``; a copyleft, weak-copyleft, Creative Commons (other than CC0) or unknown
   licence refuses execution (``refused:licence``) until the licensing reviewer approves it.

The decision ``execution_permitted`` is evaluation evidence only: it approves nothing and admits nothing.

Commands:
  gate --work DIR                    verify and classify the downloadable tools; print one JSON record each
  gate-nsjail --source DIR --binary  verify the nsjail checkout commits and classify the built binary
"""

import argparse
import hashlib
import io
import json
import re
import subprocess
import sys
import tarfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAGIC = b"\xff Go buildinf:"


def records():
    return json.loads((HERE / "tools.json").read_text(encoding="utf-8"))


def snapshot():
    return json.loads((HERE / "licences.json").read_text(encoding="utf-8"))["tools"]


def _uvarint(data, pos):
    value = shift = 0
    while True:
        b = data[pos]
        pos += 1
        value |= (b & 0x7F) << shift
        if b < 0x80:
            return value, pos
        shift += 7


def go_buildinfo(data):
    """(Go version, main module, [(path, version)] of bundled modules, replacements applied) from the
    ``.go.buildinfo`` blob of a Go 1.18+ binary, without executing it.

    The magic string can also occur elsewhere (a tool that itself reads Go binaries contains it as a
    constant), so, like Go's own reader, only 16-byte-aligned occurrences with a valid header are tried."""
    i = data.find(MAGIC)
    while i >= 0:
        if i % 16 == 0 and len(data) >= i + 32 and data[i + 14] in (4, 8) and data[i + 15] & 0x2:
            try:
                return _parse_buildinfo(data, i)
            except (IndexError, UnicodeDecodeError, ValueError):
                pass
        i = data.find(MAGIC, i + 1)
    raise ValueError("no Go 1.18+ build information")


def _parse_buildinfo(data, i):
    pos = i + 32
    n, pos = _uvarint(data, pos)
    go_version = data[pos:pos + n].decode("utf-8")
    if not go_version.startswith("go"):
        raise ValueError("not a Go version string")
    pos += n
    n, pos = _uvarint(data, pos)
    mod = data[pos:pos + n]
    if len(mod) >= 33 and mod[-17] == 0x0A:  # strip the 16-byte binary sentinels before decoding
        mod = mod[16:-16]
    mod = mod.decode("utf-8")
    main, deps = None, []
    for line in mod.splitlines():
        parts = line.split("\t")
        if parts[0] == "mod" and len(parts) >= 3:
            main = (parts[1], parts[2])
        elif parts[0] == "path" and len(parts) >= 2 and main is None:
            main = (parts[1], None)  # replaced by the "mod" line when there is one
        elif parts[0] == "dep" and len(parts) >= 3:
            deps.append((parts[1], parts[2]))
        elif parts[0] == "=>" and len(parts) >= 3 and deps:
            deps[-1] = (parts[1], parts[2])  # the replacement is what was compiled in
    return go_version, main, deps


def _expr_permitted(expr, permitted):
    expr = expr.replace("(", " ").replace(")", " ").strip()
    if " OR " in expr:
        return any(_expr_permitted(e, permitted) for e in expr.split(" OR "))
    return all(term.strip() in permitted for term in expr.split(" AND "))


def classify(components, known, permitted, overrides=None):
    """{component: verdict}; verdict is 'permitted', 'not_permitted:<licences>' or 'unknown'."""
    overrides = overrides or {}
    verdicts = {}
    for component in components:
        found = overrides.get(component, known.get(component))
        if not found:
            verdicts[component] = "unknown"
        elif all(_expr_permitted(e, permitted) for e in found):
            verdicts[component] = "permitted"
        else:
            verdicts[component] = "not_permitted:" + " AND ".join(found)
    return verdicts


def _summary(verdicts):
    blocking = {c: v for c, v in sorted(verdicts.items()) if v != "permitted"}
    return {"components": len(verdicts), "permitted": len(verdicts) - len(blocking), "blocking": blocking,
            "decision": "execution_permitted" if not blocking else "refused:licence"}


def _download(url, expected_sha256, expected_size):
    req = urllib.request.Request(url, headers={"User-Agent": "ca-tool-evaluation"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read(expected_size + 1)
    return data, hashlib.sha256(data).hexdigest()


def gate_go(name, tool, known, permitted, work):
    art = tool["artifact"]
    data, actual = _download(art["url"], art["sha256"], art["size"])
    record = {"tool": name, "version": tool["version"], "artifact": art["name"], "sha256_expected": art["sha256"],
              "sha256_actual": actual, "size": len(data)}
    if actual != art["sha256"] or len(data) != art["size"]:
        return dict(record, integrity="mismatch", decision="refused:integrity")
    record["integrity"] = "verified"
    if art.get("member"):
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            data = tar.extractfile(art["member"]).read()
        record["member_sha256"] = hashlib.sha256(data).hexdigest()
    try:
        go_version, main, deps = go_buildinfo(data)
    except ValueError:
        offsets, i = [], data.find(MAGIC)
        while i >= 0 and len(offsets) < 8:
            offsets.append({"offset": i, "header": data[i + 14:i + 48].hex()})
            i = data.find(MAGIC, i + 1)
        return dict(record, decision="refused:unverifiable", error="no readable Go build information",
                    magic_occurrences=offsets)
    record.update(go_version=go_version, main_module=main, main_module_expected=tool["main_module"])
    verdicts = classify([f"{p}@{v}" for p, v in deps], known.get(name, {}), permitted)
    if main is None or main[0] != tool["main_module"] or main[1] is None:
        # The binary does not name the expected main module (for example a build from a file argument,
        # "command-line-arguments"): its identity cannot be confirmed from the binary, so it is refused. The
        # licence classification of what it does embed is recorded for the reviewer.
        return dict(record, decision="refused:identity", licence_if_identity_confirmed=_summary(verdicts))
    out = Path(work) / name
    out.write_bytes(data)
    out.chmod(0o700)
    record.update(_summary(verdicts), binary=str(out))
    return record


def gate_python(name, tool, known, permitted, work):
    report_path = Path(work) / f"{name}-resolution.json"
    done = subprocess.run([sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed",
                           "--no-cache-dir", "--only-binary=:all:", "--report", str(report_path),
                           f"{tool['package']}=={tool['version']}"], capture_output=True, timeout=600)
    record = {"tool": name, "version": tool["version"], "artifact": tool["artifact"]["name"],
              "sha256_expected": tool["artifact"]["sha256"]}
    if done.returncode != 0:
        return dict(record, decision="refused:resolution_failed")
    report = json.loads(report_path.read_text(encoding="utf-8"))
    closure, actual = [], None
    for item in report.get("install", []):
        meta = item["metadata"]
        closure.append(f"{meta['name'].lower().replace('_', '-')}@{meta['version']}")
        if re.sub(r"[-_.]+", "-", meta["name"]).lower() == tool["package"]:
            url = item["download_info"]["url"]
            record["artifact_url"] = url
            if url.startswith("https://files.pythonhosted.org/") and url.endswith("/" + tool["artifact"]["name"]):
                # Hash the bytes actually served, not a hash the resolver reports.
                _, actual = _download(url, tool["artifact"]["sha256"], tool["artifact"]["size"])
    record.update(sha256_actual=actual, resolved=sorted(closure))
    if actual != tool["artifact"]["sha256"]:
        return dict(record, integrity="mismatch", decision="refused:integrity")
    record["integrity"] = "verified"
    normalized = {re.sub(r"[-_.]+", "-", k.split("@")[0]).lower() + "@" + k.split("@")[1]: v
                  for k, v in known.get(name, {}).items()}
    verdicts = classify(sorted(closure), normalized, permitted, tool.get("licence_overrides"))
    record.update(_summary(verdicts))
    return record


def gate(work):
    recs, known = records(), snapshot()
    permitted = set(recs["permitted_licences"])
    Path(work).mkdir(parents=True, exist_ok=True)
    results = []
    for name, tool in recs["tools"].items():
        try:
            if tool["kind"] == "go-binary":
                results.append(gate_go(name, tool, known, permitted, work))
            elif tool["kind"] == "python-package":
                results.append(gate_python(name, tool, known, permitted, work))
        except Exception as exc:  # noqa: BLE001 - an unverifiable artifact is refused, never executed
            results.append({"tool": name, "version": tool["version"], "decision": "refused:unverifiable",
                            "error": type(exc).__name__, "detail": str(exc)[:200]})
    return results


def gate_nsjail(source, binary):
    tool = records()["tools"]["nsjail"]
    permitted = set(records()["permitted_licences"])

    def git(*args):
        return subprocess.run(["git", "-C", str(source), *args], capture_output=True, text=True,
                              check=True).stdout.strip()
    record = {"tool": "nsjail", "version": tool["version"], "commit_expected": tool["commit"],
              "commit_actual": git("rev-parse", "HEAD"),
              "kafel_expected": tool["submodules"]["kafel"]["commit"],
              "kafel_actual": git("-C", "kafel", "rev-parse", "HEAD"),
              "tree_clean": git("status", "--porcelain", "--ignore-submodules=none", "--untracked-files=no") == ""}
    if (record["commit_actual"], record["kafel_actual"]) != (tool["commit"], tool["submodules"]["kafel"]["commit"]):
        return dict(record, integrity="mismatch", decision="refused:integrity")
    record["integrity"] = "verified (git commit of the tag and of the submodule)"
    record["binary_sha256"] = hashlib.sha256(Path(binary).read_bytes()).hexdigest()
    ldd = subprocess.run(["ldd", str(binary)], capture_output=True, text=True, check=True).stdout
    libs = sorted({line.split()[0] for line in ldd.splitlines() if line.strip()})
    verdicts, platform = {}, {}
    for lib in libs:
        match = next((v for k, v in tool["linked_libraries"].items() if lib.startswith(k) or k in lib), None)
        if match is None:
            verdicts[lib] = "unknown"
        elif match.startswith("platform:"):
            platform[lib] = match
        else:
            verdicts[lib] = "permitted" if _expr_permitted(match, permitted) else "not_permitted:" + match
    verdicts["nsjail@3.6"] = "permitted"
    verdicts["kafel@" + tool["submodules"]["kafel"]["commit"][:12]] = "permitted"
    record.update(_summary(verdicts), platform_libraries=platform, linked=libs)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("gate")
    g.add_argument("--work", required=True)
    n = sub.add_parser("gate-nsjail")
    n.add_argument("--source", required=True)
    n.add_argument("--binary", required=True)
    args = parser.parse_args(argv)
    if args.command == "gate":
        for result in gate(args.work):
            print(json.dumps(result, sort_keys=True))
        return 0
    result = gate_nsjail(args.source, args.binary)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["decision"] == "execution_permitted" else 3


if __name__ == "__main__":
    sys.exit(main())
