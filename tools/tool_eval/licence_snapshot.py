"""Refresh ``licences.json``: the licence data the CA-MS-04 tool-evaluation gate classifies against.

Run by hand, with network access, by an engineer (never in CI). For each Go tool it reads the tool's ``go.mod``
at its pinned tag (GitHub contents API) and, for pip-audit, the resolved dependency graph (deps.dev); then it
records each module's or package's licence expressions as deps.dev reports them. Only public package names and
versions are sent. The gate in ``evaluate.py`` refuses any embedded module missing from this snapshot.
"""

import base64
import datetime as dt
import json
import re
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEPS = "https://api.deps.dev/v3/systems/"


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "ca-tool-evaluation", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def q(s):
    return urllib.parse.quote(s, safe="")


def go_modules(repo, tag):
    text = base64.b64decode(get(f"https://api.github.com/repos/{repo}/contents/go.mod?ref={tag}")["content"]).decode()
    mods = []
    for block in re.findall(r"require \((.*?)\)", text, re.S) + re.findall(r"^require (\S+ \S+)", text, re.M):
        mods += re.findall(r"^\s*(\S+)\s+(v\S+)", block, re.M)
    return sorted(set(mods))


def licences(system, items):
    def one(item):
        try:
            found = get(f"{DEPS}{system}/packages/{q(item[0])}/versions/{q(item[1])}").get("licenses") or []
        except Exception:  # noqa: BLE001 - recorded as unknown, which the gate refuses
            found = []
        return f"{item[0]}@{item[1]}", found
    with ThreadPoolExecutor(16) as ex:
        return dict(sorted(ex.map(one, items)))


def main():
    tools = json.loads((HERE / "tools.json").read_text(encoding="utf-8"))["tools"]
    out = {"source": "deps.dev v3 API (licence expressions as reported) and GitHub go.mod at each pinned tag",
           "retrieved": dt.date.today().isoformat(), "tools": {}}
    for name, tool in tools.items():
        if tool["kind"] == "go-binary":
            out["tools"][name] = licences("go", go_modules(tool["repository"], tool["tag"]))
        elif tool["kind"] == "python-package":
            graph = get(f"{DEPS}pypi/packages/{q(tool['package'])}/versions/{q(tool['version'])}:dependencies")
            nodes = sorted({(n["versionKey"]["name"], n["versionKey"]["version"]) for n in graph["nodes"]})
            out["tools"][name] = licences("pypi", nodes)
    (HERE / "licences.json").write_text(json.dumps(out, indent=1, sort_keys=True) + "\n", encoding="utf-8",
                                        newline="\n")
    print({k: len(v) for k, v in out["tools"].items()})


if __name__ == "__main__":
    sys.exit(main())
