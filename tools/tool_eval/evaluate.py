"""CA-MS-04 E-1 tool evaluation gate (owner GOs of 2026-12-11, sections A to C). Standard library only.

Runs in the disposable runners of the scratch workflow ``ca-ms-04-tool-evaluation``, never in a required job.
Before an approved tool may be executed, for each tool in ``tools.json``:

1. **Integrity.** The exact release artifact is downloaded from its official URL and refused unless its SHA-256
   equals the pinned value (``refused:integrity``). pip-audit is installed only from the hash lock
   ``pip-audit.lock`` (``--require-hashes --no-deps``) into a disposable virtual environment, so no version can
   drift; ``pip check`` must then pass.
2. **Identity.** A Go binary's embedded build information must name the pinned main module and tag. Gitleaks
   8.30.1 is built from ``main.go`` and names neither, which is not by itself evidence of a wrong binary; its
   identity is accepted only with evidence that a pinned source build reproduces the release binary byte for
   byte (``--identity-evidence``). A self-reported version string is never the only identity evidence.
3. **Components.** For a Go binary, the modules Go embeds in it (read from the bytes, not by executing it); for
   pip-audit, every locked package; for nsjail, the libraries the built binary links.
4. **Licences.** Each component's licence comes from ``licence_resolutions.json`` (exact-version evidence) when
   recorded there, else from the deps.dev snapshot ``licences.json``. A component whose licence is missing,
   or whose recorded class needs a ruling, is refused (``unknown``), always.
   * Every term on ``permitted_licences``: permitted (normal policy).
   * Otherwise every term permitted or in the **B-12 evaluation exception** (identified MPL, LGPL, GPL and
     Creative Commons licences): permitted **only** in the scope ``e1-evaluation`` and recorded as
     ``evaluation_permitted_under_exception``. In any other scope such a tool is ``refused:scope``.

``execution_permitted`` and ``evaluation_permitted_under_exception`` are evaluation evidence only: they approve
nothing, admit nothing and are not dependency admission.

Commands:
  gate --work DIR [--only TOOL] [--scope SCOPE] [--identity-evidence FILE] [--out FILE]
  gate-nsjail --source DIR --binary FILE [--scope SCOPE]
"""

import argparse
import hashlib
import io
import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
MAGIC = b"\xff Go buildinf:"
EVALUATION_SCOPE = "e1-evaluation"
PERMITTED_DECISIONS = ("execution_permitted", "evaluation_permitted_under_exception")


def records():
    return json.loads((HERE / "tools.json").read_text(encoding="utf-8"))


def snapshot():
    return json.loads((HERE / "licences.json").read_text(encoding="utf-8"))["tools"]


def resolutions():
    return json.loads((HERE / "licence_resolutions.json").read_text(encoding="utf-8"))["components"]


def _uvarint(data, pos):
    value = shift = 0
    while True:
        b = data[pos]
        pos += 1
        value |= (b & 0x7F) << shift
        if b < 0x80:
            return value, pos
        shift += 7


def go_buildinfo(data, settings=None):
    """(Go version, main module, [(path, version)] of bundled modules, replacements applied) from the
    ``.go.buildinfo`` blob of a Go 1.18+ binary, without executing it. ``settings``, if a dict, receives the
    ``build`` lines (flags, tags, CGO and target), which a reproducible build must match.

    The magic string can also occur elsewhere (a tool that itself reads Go binaries contains it as a
    constant), so, like Go's own reader, only 16-byte-aligned occurrences with a valid header are tried."""
    i = data.find(MAGIC)
    while i >= 0:
        if i % 16 == 0 and len(data) >= i + 32 and data[i + 14] in (4, 8) and data[i + 15] & 0x2:
            try:
                return _parse_buildinfo(data, i, settings)
            except (IndexError, UnicodeDecodeError, ValueError):
                pass
        i = data.find(MAGIC, i + 1)
    raise ValueError("no Go 1.18+ build information")


def _parse_buildinfo(data, i, settings=None):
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
        elif parts[0] == "build" and len(parts) >= 2 and isinstance(settings, dict):
            key, _, value = parts[1].partition("=")
            settings[key] = value
    return go_version, main, deps


def pep503(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def version_key(version):
    """Release versions compared without trailing zero components (``5.0`` equals ``5.0.0``), the
    normalisation deps.dev applies; anything else must match exactly."""
    parts = version.split(".")
    while len(parts) > 1 and parts[-1] == "0":
        parts.pop()
    return ".".join(parts)


def _terms(expr):
    return [t for t in re.split(r"\s+(?:AND|OR)\s+|[()]", expr) if t.strip()]


def _expr_ok(expr, allowed):
    """True when the SPDX-style expression is satisfiable with licences in ``allowed`` (OR picks any branch)."""
    expr = expr.strip()
    while expr.startswith("(") and expr.endswith(")") and _balanced(expr[1:-1]):
        expr = expr[1:-1].strip()
    for op in (" OR ", " AND "):
        parts = _split_top(expr, op)
        if len(parts) > 1:
            results = [_expr_ok(p, allowed) for p in parts]
            return any(results) if op == " OR " else all(results)
    return expr in allowed


def _balanced(s):
    depth = 0
    for ch in s:
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth < 0:
            return False
    return depth == 0


def _split_top(expr, op):
    parts, depth, start, i = [], 0, 0, 0
    while i < len(expr):
        ch = expr[i]
        depth += {"(": 1, ")": -1}.get(ch, 0)
        if depth == 0 and expr.startswith(op, i):
            parts.append(expr[start:i])
            start = i + len(op)
            i = start
            continue
        i += 1
    parts.append(expr[start:])
    return [p.strip() for p in parts]


_expr_permitted = _expr_ok  # earlier name, kept for the existing tests


def policy():
    recs = records()
    exception = recs["evaluation_exception"]
    return set(recs["permitted_licences"]), set(exception["licences"])


def exact_approvals(tool_name, ecosystem):
    """{name@version: expression} approved by the owner for this tool only (tools.json
    ``evaluation_exception.exact_components``). An approval names one component at one version; it never
    extends to another version, another expression, another tool or another scope."""
    return {a["component"]: a["classification"]
            for a in records()["evaluation_exception"].get("exact_components", [])
            if tool_name in a["tools"] and a["ecosystem"] == ecosystem}


def lookup(component, ecosystem, known, resolved):
    """(licence expressions, source) for ``name@version``: an exact-version resolution first, then the
    snapshot (with deps.dev's version normalisation), else ([], None)."""
    name, _, version = component.rpartition("@")
    rkey = f"{ecosystem}:{pep503(name) if ecosystem == 'pypi' else name}@{version}"
    if rkey in resolved:
        entry = resolved[rkey]
        if entry["status"] == "unresolved_policy_class":
            return [], "resolution:" + entry["status"]
        return [entry["expression"]], "resolution:" + entry["status"]
    for key, found in known.items():
        kname, _, kversion = key.rpartition("@")
        same_name = pep503(kname) == pep503(name) if ecosystem == "pypi" else kname == name
        if same_name and (kversion == version or (ecosystem == "pypi" and version_key(kversion) == version_key(version))):
            return list(found), "snapshot"
    return [], None


def classify(components, known, permitted, overrides=None, *, exception=(), ecosystem="go", resolved=None,
             exact=None):
    """{component: verdict}: 'permitted', 'exception:<expr>', 'not_permitted:<expr>' or 'unknown'.
    Several snapshot entries for one component are combined with AND (conservatively). ``exact`` holds
    owner approvals of single components ({name@version: expression}); one applies only when the
    identified expression is exactly the approved one."""
    overrides, resolved, exact = overrides or {}, resolved or {}, exact or {}
    allowed_with_exception = set(permitted) | set(exception)
    verdicts = {}
    for component in components:
        found = overrides.get(component)
        if found is None:
            found, _ = lookup(component, ecosystem, known, resolved)
        if not found:
            verdicts[component] = "unknown"
            continue
        expr = " AND ".join(f"({e})" if (" OR " in e or " AND " in e) else e for e in found)
        if _expr_ok(expr, permitted):
            verdicts[component] = "permitted"
        elif exception and _expr_ok(expr, allowed_with_exception):
            verdicts[component] = "exception:" + expr
        elif exception and exact.get(component) == expr:
            verdicts[component] = "exception:" + expr
        else:
            verdicts[component] = "not_permitted:" + expr
    return verdicts


def _summary(verdicts, scope=EVALUATION_SCOPE):
    blocking = {c: v for c, v in sorted(verdicts.items()) if v == "unknown" or v.startswith("not_permitted")}
    excepted = {c: v.split(":", 1)[1] for c, v in sorted(verdicts.items()) if v.startswith("exception:")}
    if blocking:
        decision = "refused:licence"
    elif excepted and scope != EVALUATION_SCOPE:
        decision = "refused:scope"
    elif excepted:
        decision = "evaluation_permitted_under_exception"
    else:
        decision = "execution_permitted"
    return {"components": len(verdicts), "permitted": sum(v == "permitted" for v in verdicts.values()),
            "under_exception": excepted, "blocking": blocking, "decision": decision, "scope": scope}


def _download(url, expected_sha256, expected_size):
    req = urllib.request.Request(url, headers={"User-Agent": "ca-tool-evaluation"})
    with urllib.request.urlopen(req, timeout=300) as r:
        data = r.read(expected_size + 1)
    return data, hashlib.sha256(data).hexdigest()


def identity_from_evidence(tool, member_sha256, evidence):
    """Gitleaks: accept identity only from a reproducible pinned source build that matches byte for byte."""
    rule = tool.get("identity", {})
    if rule.get("method") != "reproducible_source_build":
        return False, "no identity method"
    if not evidence:
        return False, "no reproducible-build evidence supplied"
    ok = (evidence.get("tool") == tool["repository"] and evidence.get("source_commit") == tool["commit"]
          and evidence.get("toolchain_sha256") == rule["toolchain"]["sha256"]
          and evidence.get("built_sha256") == member_sha256 == tool["artifact"]["member_sha256"])
    return ok, "reproducible source build matches the release binary" if ok else "reproducible build does not match"


def identity_build(name, work, out):
    """Rebuild ``name`` from its pinned commit with the pinned Go toolchain and the build recorded in the release
    binary, and write identity evidence (the built binary's SHA-256). Disposable runner only: the toolchain,
    module cache and source are placed at the release build's absolute paths, which the caller has created and
    handed to this user. Module downloads are checked by the go command against go.sum and sum.golang.org."""
    tool = records()["tools"][name]
    rule = tool["identity"]
    chain, build, paths = rule["toolchain"], rule["build"], rule["build"]["paths"]
    evidence = {"name": name, "tool": tool["repository"], "tag": tool["tag"], "method": rule["method"]}
    data, actual = _download(chain["url"], chain["sha256"], chain["size"])
    evidence["toolchain_sha256"] = actual
    if actual != chain["sha256"]:
        evidence["result"] = "toolchain hash mismatch; nothing built"
        Path(out).write_text(json.dumps(evidence, indent=1) + "\n", encoding="utf-8")
        return 3
    goroot = Path(paths["goroot"])
    with tempfile.TemporaryDirectory(dir=work) as staging:
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as tar:
            tar.extractall(staging, filter="data")
        goroot.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(Path(staging) / "go"), str(goroot))
    source = Path(paths["source"])
    source.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", "--quiet", "--branch", tool["tag"], "--depth", "1",
                    f"https://github.com/{tool['repository']}.git", str(source)], check=True, timeout=600)
    commit = subprocess.run(["git", "-C", str(source), "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()
    evidence["source_commit"] = commit
    if commit != tool["commit"]:
        evidence["result"] = "source commit mismatch; nothing built"
        Path(out).write_text(json.dumps(evidence, indent=1) + "\n", encoding="utf-8")
        return 3
    env = {"PATH": f"{goroot}/bin:/usr/bin:/bin", "HOME": str(Path(work)), "GOROOT": str(goroot),
           "GOPATH": paths["gopath"], "GOMODCACHE": f"{paths['gopath']}/pkg/mod", "GOTOOLCHAIN": "local",
           "GOFLAGS": "", "GOPROXY": "https://proxy.golang.org", "GOSUMDB": "sum.golang.org",
           "GOCACHE": str(Path(work) / "gocache"), **build["env"]}
    built = Path(work) / f"{name}-rebuilt"
    done = subprocess.run([str(goroot / "bin" / "go"), "build", f"-tags={build['tags']}",
                           f"-ldflags={build['ldflags']}", "-o", str(built), build["main"]],
                          cwd=source, env=env, capture_output=True, timeout=1800)
    evidence["go_version"] = subprocess.run([str(goroot / "bin" / "go"), "version"], env=env, capture_output=True,
                                            text=True).stdout.strip()
    if done.returncode:
        evidence["result"] = "build failed"
        evidence["stderr_tail"] = done.stderr[-600:].decode("utf-8", "replace")
        Path(out).write_text(json.dumps(evidence, indent=1) + "\n", encoding="utf-8")
        return 3
    evidence["built_sha256"] = hashlib.sha256(built.read_bytes()).hexdigest()
    settings = {}
    go_buildinfo(built.read_bytes(), settings)
    evidence["built_settings"] = settings
    evidence["expected_member_sha256"] = tool["artifact"]["member_sha256"]
    evidence["result"] = ("byte-identical to the release binary"
                          if evidence["built_sha256"] == tool["artifact"]["member_sha256"] else
                          "differs from the release binary")
    Path(out).write_text(json.dumps(evidence, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(evidence, sort_keys=True))
    return 0 if evidence["result"].startswith("byte-identical") else 3


def gate_go(name, tool, known, resolved, permitted, exception, work, scope, evidence=None):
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
    settings = {}
    try:
        go_version, main, deps = go_buildinfo(data, settings)
    except ValueError:
        return dict(record, decision="refused:unverifiable", error="no readable Go build information")
    record.update(go_version=go_version, main_module=main, build_settings=settings)
    # A binary built from a file (goreleaser ``main: main.go``) names no module: "command-line-arguments". Its own
    # code is then the pinned main module at "(devel)", once identity is established by reproducible build.
    own = [f"{tool['main_module']}@(devel)"] if main and main[1] is None and tool.get("identity") else []
    verdicts = classify([f"{p}@{v}" for p, v in deps] + own,
                        known.get(name, {}), permitted, exception=exception, ecosystem="go", resolved=resolved,
                        exact=exact_approvals(name, "go"))
    summary = _summary(verdicts, scope)
    if main == (tool["main_module"], tool["tag"]):
        record["identity"] = "build information names the pinned main module and tag (with the pinned SHA-256)"
    else:
        ok, why = identity_from_evidence(tool, record.get("member_sha256"), evidence)
        record["identity"] = why
        if not ok:
            return dict(record, decision="refused:identity", licence_if_identity_confirmed=summary)
    record.update(summary)
    if record["decision"] in PERMITTED_DECISIONS:
        out = Path(work) / name
        out.write_bytes(data)
        out.chmod(0o700)
        record["binary"] = str(out)
    return record


def read_lock(path):
    """{name@version: sha256} from a pip requirements file with exactly one hash per pinned package."""
    entries, text = {}, Path(path).read_text(encoding="utf-8")
    for match in re.finditer(r"^([A-Za-z0-9][A-Za-z0-9._-]*)==(\S+) \\\n\s+--hash=sha256:([0-9a-f]{64})\s*$", text,
                             re.M):
        entries[f"{pep503(match.group(1))}@{match.group(2)}"] = match.group(3)
    return entries


def gate_python(name, tool, known, resolved, permitted, exception, work, scope):
    lock_path = HERE / tool["lock"]
    lock = read_lock(lock_path)
    record = {"tool": name, "version": tool["version"], "artifact": tool["artifact"]["name"],
              "sha256_expected": tool["artifact"]["sha256"], "lock": tool["lock"], "locked": sorted(lock)}
    pinned = lock.get(f"{tool['package']}@{tool['version']}")
    if pinned != tool["artifact"]["sha256"]:
        return dict(record, integrity="mismatch", decision="refused:integrity",
                    detail="the lock does not pin the approved wheel hash")
    venv = Path(work) / f"{name}-venv"
    subprocess.run([sys.executable, "-m", "venv", str(venv)], check=True, capture_output=True, timeout=300)
    py = venv / "bin" / "python"
    install = subprocess.run([str(py), "-m", "pip", "install", "--no-cache-dir", "--require-hashes", "--no-deps",
                              "--only-binary=:all:", "-r", str(lock_path)], capture_output=True, timeout=900)
    if install.returncode != 0:
        return dict(record, decision="refused:integrity", detail="hash-locked install failed",
                    stderr_tail=install.stderr[-400:].decode("utf-8", "replace"))
    check = subprocess.run([str(py), "-m", "pip", "check"], capture_output=True, timeout=300)
    frozen = subprocess.run([str(py), "-m", "pip", "list", "--format=json"], capture_output=True, check=True,
                            timeout=300)
    installed = {f"{pep503(p['name'])}@{p['version']}" for p in json.loads(frozen.stdout)}
    record.update(integrity="verified (every package hash-checked by pip --require-hashes)",
                  pip_check=check.returncode == 0, installed_not_locked=sorted(installed - set(lock)))
    # The venv's own pip and setuptools come from the interpreter, not the lock; they are recorded, not run.
    drift = [p for p in installed - set(lock) if pep503(p.split("@")[0]) not in ("pip", "setuptools")]
    if check.returncode != 0 or drift:
        return dict(record, decision="refused:drift", detail=check.stdout[-400:].decode("utf-8", "replace"))
    verdicts = classify(sorted(lock), known.get(name, {}), permitted, exception=exception, ecosystem="pypi",
                        resolved=resolved)
    record.update(_summary(verdicts, scope))
    if record["decision"] in PERMITTED_DECISIONS:
        record["binary"] = str(venv / "bin" / "pip-audit")
    return record


def gate(work, only=None, scope=EVALUATION_SCOPE, evidence=None):
    recs, known, resolved = records(), snapshot(), resolutions()
    permitted, exception = policy()
    Path(work).mkdir(parents=True, exist_ok=True)
    results = []
    for name, tool in recs["tools"].items():
        if only and name not in only:
            continue
        try:
            if tool["kind"] == "go-binary":
                results.append(gate_go(name, tool, known, resolved, permitted, exception, work, scope,
                                       (evidence or {}).get(name)))
            elif tool["kind"] == "python-package":
                results.append(gate_python(name, tool, known, resolved, permitted, exception, work, scope))
        except Exception as exc:  # noqa: BLE001 - an unverifiable artifact is refused, never executed
            results.append({"tool": name, "version": tool["version"], "decision": "refused:unverifiable",
                            "error": type(exc).__name__, "detail": str(exc)[:200]})
    return results


def gate_nsjail(source, binary, scope=EVALUATION_SCOPE):
    tool = records()["tools"]["nsjail"]
    permitted, exception = policy()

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
    if not record["tree_clean"]:
        return dict(record, integrity="modified source", decision="refused:integrity")
    record["integrity"] = "verified (git commit of the tag and of the submodule; unmodified tree)"
    record["binary_sha256"] = hashlib.sha256(Path(binary).read_bytes()).hexdigest()
    ldd = subprocess.run(["ldd", str(binary)], capture_output=True, text=True, check=True).stdout
    libs = sorted({line.split()[0] for line in ldd.splitlines() if line.strip()})
    overrides, platform = {}, {}
    for lib in libs:
        match = next((v for k, v in tool["linked_libraries"].items() if lib.startswith(k) or k in lib), None)
        if match is None:
            continue  # absent from overrides: classified "unknown"
        if match.startswith("platform:"):
            platform[lib] = match
        else:
            overrides[lib] = [match]
    overrides["nsjail@3.6"] = [tool["licence"]]
    kafel = "kafel@" + tool["submodules"]["kafel"]["commit"][:12]
    overrides[kafel] = [tool["submodules"]["kafel"]["licence"]]
    components = [lib for lib in libs if lib not in platform] + ["nsjail@3.6", kafel]
    verdicts = classify(components, {}, permitted, overrides, exception=exception)
    record.update(_summary(verdicts, scope), platform_libraries=platform, linked=libs)
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    g = sub.add_parser("gate")
    g.add_argument("--work", required=True)
    g.add_argument("--only", action="append")
    g.add_argument("--scope", default=EVALUATION_SCOPE)
    g.add_argument("--identity-evidence", action="append", default=[])
    g.add_argument("--out")
    n = sub.add_parser("gate-nsjail")
    n.add_argument("--source", required=True)
    n.add_argument("--binary", required=True)
    n.add_argument("--scope", default=EVALUATION_SCOPE)
    ib = sub.add_parser("identity-build")
    ib.add_argument("--tool", required=True)
    ib.add_argument("--work", required=True)
    ib.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    if args.command == "identity-build":
        Path(args.work).mkdir(parents=True, exist_ok=True)
        return identity_build(args.tool, args.work, args.out)
    if args.command == "gate":
        evidence = {}
        for path in args.identity_evidence:
            doc = json.loads(Path(path).read_text(encoding="utf-8"))
            evidence[doc["name"]] = doc
        results = gate(args.work, args.only, args.scope, evidence)
        for result in results:
            print(json.dumps(result, sort_keys=True))
        if args.out:
            Path(args.out).write_text(json.dumps({r["tool"]: r for r in results}, indent=1, sort_keys=True) + "\n",
                                      encoding="utf-8")
        return 0
    result = gate_nsjail(args.source, args.binary, args.scope)
    print(json.dumps(result, sort_keys=True))
    return 0 if result["decision"] in PERMITTED_DECISIONS else 3


if __name__ == "__main__":
    sys.exit(main())
