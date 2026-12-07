"""CA-P2-007c product kit: candidate and toolkit manifests, the candidate verifier and isolated invocation.

Separation (protocol section 9, D7):
- the pinned candidate runs only from its own clean checkout of the candidate commit;
- the toolkit runs from a separate clean checkout and never imports the engine (``cloud_autopsy``);
- the candidate is invoked only as a separate process, through a fixed bootstrap that runs the candidate's own
  tool with ``python -I -S -B``: isolated mode (no PYTHON* variables, no user site), no ``site`` module (so no
  ``.pth`` hooks and no site-packages), and no bytecode written into the candidate tree. Its import path is
  exactly the interpreter's standard library, the candidate checkout and, for database mode only, one verified
  directory holding the hash-locked driver tree;
- the environment is built from an allowlist; nothing else is inherited.
Any verification failure raises KitError, and the executor stops.
"""

import base64
import csv
import io
import json
import os
import re
import subprocess
import sys
import zipfile
from pathlib import Path

import pk_schemas as S
from pk_common import (KIT_VERSION, KitError, digest, inside, load_json, sha256, tree_state)

KIT_DIR = Path(__file__).resolve().parent
CANDIDATE_MANIFEST = KIT_DIR / "candidate-7796c08.json"
CANDIDATE_FILES = ("deploy/kind/cluster.yaml", "deploy/kind/incident.yaml", "deploy/kind/incident_workload.py",
                   "deploy/kind/rbac-incident.yaml", "deploy/kind/rbac-incident-nolog.yaml", "requirements-db.txt",
                   "tools/collect_k8s.py", "tools/create_investigation.py", "tools/investigation_demo.py",
                   "db/test/compose.yaml")
MIGRATIONS = "src/cloud_autopsy/db/migrations"
COLLECTOR_ARGS = ["--ordering-rules", "0.3", "--pod-logs", "--no-events",
                  "--declare-limit", "checkout-api:DB_POOL_MAX:pool.maxConnections"]
ENV_ALLOW = ("PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR", "DOCKER_HOST")
IMAGE_RE = re.compile(r"[a-z0-9][a-z0-9._/-]*(?::[A-Za-z0-9._-]+)?@sha256:[0-9a-f]{64}")

# Runs a candidate tool: fixed sys.path, then the tool as __main__. argv: tool, json(extra paths), tool args.
BOOTSTRAP = (
    "import json,runpy,sys\n"
    "tool=sys.argv[1]\n"
    "extra=json.loads(sys.argv[2])\n"
    "sys.path[:]=[p for p in sys.path if p]+extra\n"
    "sys.argv=[tool]+sys.argv[3:]\n"
    "runpy.run_path(tool,run_name='__main__')\n")

# Reports what the candidate process actually loads. argv: candidate root.
PROBE = (
    "import json,os,sys,sysconfig\n"
    "root=sys.argv[1]\n"
    "sys.path.insert(0,os.path.join(root,'src'))\n"
    "import cloud_autopsy\n"
    "from cloud_autopsy import engine as E, contracts as K\n"
    "from cloud_autopsy.engine import mechanisms as M\n"
    "from cloud_autopsy.app import k8s_recording as R\n"
    "rv=E.required_rule_versions(3)\n"
    "cp=K.CONTRACT_PROFILES[3]\n"
    "out={'flags':{'isolated':sys.flags.isolated,'no_site':sys.flags.no_site,"
    "'ignore_environment':sys.flags.ignore_environment,'no_user_site':sys.flags.no_user_site,"
    "'dont_write_bytecode':sys.dont_write_bytecode},"
    "'python':'%d.%d'%sys.version_info[:2],'version':sys.version,'executable':sys.executable,'sys_path':sys.path,"
    "'stdlib':[sysconfig.get_paths()[k] for k in ('stdlib','platstdlib')],'base_prefix':sys.base_prefix,"
    "'modules':sorted({m.__file__ for n,m in list(sys.modules.items()) if n.split('.')[0]=='cloud_autopsy'"
    " and getattr(m,'__file__',None)}),"
    "'site_loaded':'site' in sys.modules,"
    "'env_keys':sorted(os.environ),"
    "'versions':{'engine':E.ENGINE_VERSION,'result':E.RESULT_VERSION,'timeline_rules':rv['timeline-rules'],"
    "'catalog':rv['mechanism-catalog'],'clock_declaration':rv['clock-declaration'],'rule_profile':3,"
    "'contract_profile':4,'observation_kinds':cp['observation-kinds'],'acquisition_batch':cp['acquisition-batch'],"
    "'recording':R.RECORDING_VERSION_V7},"
    "'mechanisms':sorted(M.MECHANISMS)}\n"
    "print(json.dumps(out,sort_keys=True))\n")


def candidate_env(extra=None, home=None):
    """A fresh environment from an allowlist. No PYTHON*, cloud credentials, KUBECONFIG or proxies leak in."""
    env = {k: os.environ[k] for k in ENV_ALLOW if k in os.environ}
    env.update({"LC_ALL": "C.UTF-8", "LANG": "C.UTF-8", "TZ": "UTC", "PYTHONDONTWRITEBYTECODE": "1"})
    if home is not None:
        env["HOME"] = env["USERPROFILE"] = str(home)
    for k, v in (extra or {}).items():
        if k.startswith("PYTHON") or k in ("KUBECONFIG",) or re.match(r"(AWS|AZURE|GOOGLE|GCP|ARM)_", k):
            raise KitError(f"environment variable {k} may not be passed to the candidate")
        env[k] = v
    return env


def candidate_argv(interpreter, candidate_root, tool_rel, args, extra_paths=()):
    tool = Path(candidate_root) / tool_rel
    if not inside(tool, candidate_root):
        raise KitError(f"{tool_rel}: escapes the candidate checkout")
    return [str(interpreter), "-I", "-S", "-B", "-c", BOOTSTRAP, str(tool),
            json.dumps([str(p) for p in extra_paths]), *[str(a) for a in args]]


PROBE_BOOT = ("import json,sys\n"
              "extra=json.loads(sys.argv[1])\n"
              "sys.path[:]=[p for p in sys.path if p]+extra\n"
              "sys.argv=['probe']+sys.argv[2:]\n")


def probe_candidate(interpreter, candidate_root, extra_paths=()):
    """Run the probe exactly as candidate tools run: -I -S -B, the same import path, the same environment."""
    argv = [str(interpreter), "-I", "-S", "-B", "-c", PROBE_BOOT + PROBE,
            json.dumps([str(p) for p in extra_paths]), str(candidate_root)]
    done = subprocess.run(argv, capture_output=True, env=candidate_env(), cwd=str(candidate_root), timeout=120)
    if done.returncode != 0:
        raise KitError(f"candidate probe failed: {done.stderr.decode('utf-8', 'replace')[-400:]}")
    return json.loads(done.stdout)


def check_probe(probe, candidate_root, manifest, extra_paths=()):
    """Problems with what the candidate process loaded (empty when isolated and matching the manifest)."""
    problems = []
    flags = probe["flags"]
    for flag in ("isolated", "no_site", "ignore_environment", "no_user_site"):
        if not flags.get(flag):
            problems.append(f"candidate process: {flag} is off")
    if not flags.get("dont_write_bytecode"):
        problems.append("candidate process: bytecode writing is on")
    if probe.get("site_loaded"):
        problems.append("candidate process: the site module was loaded (.pth hooks possible)")
    if probe["python"] != manifest["python"]:
        problems.append(f"candidate interpreter is Python {probe['python']}, manifest pins {manifest['python']}")
    approved = [Path(p).resolve() for p in extra_paths]
    base = Path(probe["base_prefix"]).resolve()
    exact = {base, base / "DLLs"}          # Windows layout: the prefix and DLLs directory themselves
    for entry in probe["sys_path"]:
        p = Path(entry).resolve()
        if p in approved:
            continue
        if any(part in ("site-packages", "dist-packages") for part in p.parts):
            problems.append(f"candidate import path includes a site-packages directory: {entry}")
        elif not (inside(p, candidate_root) or p in exact
                  or any(inside(p, s) for s in probe["stdlib"])
                  or (p.suffix == ".zip" and p.parent in (base, base / "lib"))):
            problems.append(f"candidate import path entry outside the candidate, stdlib and approved paths: {entry}")
    for f in probe["modules"]:
        if not inside(f, Path(candidate_root) / "src"):
            problems.append(f"cloud_autopsy module loaded from outside the candidate checkout: {f}")
    if not probe["modules"]:
        problems.append("candidate process loaded no cloud_autopsy module")
    leaked = [k for k in probe["env_keys"] if k.startswith("PYTHON") and k != "PYTHONDONTWRITEBYTECODE"
              or k == "KUBECONFIG" or re.match(r"(AWS|AZURE|GOOGLE|GCP|ARM)_", k)]
    if leaked:
        problems.append(f"candidate environment carries {leaked}")
    if probe["versions"] != manifest["versions"]:
        problems.append(f"candidate versions {probe['versions']} differ from the manifest")
    if probe["mechanisms"] != manifest["mechanisms"]:
        problems.append("candidate mechanism catalog differs from the manifest")
    return problems


def _image_refs(text):
    return sorted(set(IMAGE_RE.findall(text)))


def describe_candidate(candidate_root, interpreter):
    """Build the candidate manifest from a clean candidate checkout (run once; the result is reviewed and
    committed as candidate-<sha>.json)."""
    head, tree, status = tree_state(candidate_root)
    if status:
        raise KitError(f"candidate checkout is not clean: {status[:5]}")
    root = Path(candidate_root)
    probe = probe_candidate(interpreter, root)
    migrations = {p.name: sha256(p.read_bytes()) for p in sorted((root / MIGRATIONS).glob("*.sql"))}
    files = {rel: sha256((root / rel).read_bytes()) for rel in CANDIDATE_FILES}
    node = _image_refs((root / "deploy/kind/cluster.yaml").read_text(encoding="utf-8"))
    workload = _image_refs((root / "deploy/kind/incident.yaml").read_text(encoding="utf-8"))
    postgres = _image_refs((root / "db/test/compose.yaml").read_text(encoding="utf-8"))
    if len(node) != 1 or len(workload) != 1 or len(postgres) != 1:
        raise KitError("the candidate must pin exactly one node, one workload and one PostgreSQL image")
    return S.validate_candidate_manifest({
        "manifest_version": S.CANDIDATE_VERSION, "candidate_commit": head, "candidate_tree": tree,
        "python": probe["python"], "versions": probe["versions"], "mechanisms": probe["mechanisms"],
        "migrations": migrations, "files": files, "images": {"kind_node": node[0], "workload": workload[0], "postgres": postgres[0]},
        "collector_args": COLLECTOR_ARGS})


def load_candidate_manifest(path=CANDIDATE_MANIFEST):
    return S.validate_candidate_manifest(load_json(path, "candidate manifest"))


def toolkit_manifest(toolkit_root):
    head, tree, status = tree_state(toolkit_root)
    problems = toolkit_status_problems(status)
    if problems:
        raise KitError(f"toolkit checkout is not clean: {problems[:5]}")
    kit = Path(toolkit_root) / "tools" / "product_kit"
    if not inside(KIT_DIR, toolkit_root) or kit.resolve() != KIT_DIR:
        raise KitError("the running toolkit is not the toolkit checkout it describes")
    files = {p.relative_to(toolkit_root).as_posix(): sha256(p.read_bytes())
             for p in sorted(kit.iterdir()) if p.is_file() and p.suffix in (".py", ".json")}
    return S.validate_toolkit_manifest({"manifest_version": S.TOOLKIT_VERSION, "kit_version": KIT_VERSION,
                                        "toolkit_commit": head, "toolkit_tree": tree, "files": files})


def toolkit_status_problems(status):
    """The toolkit tree may hold only ignored bytecode caches; anything else is a local change."""
    out = []
    for line in status:
        path = line[3:]
        if line.startswith("!! ") and ("__pycache__/" in path or path.endswith(".pyc")):
            continue
        out.append(line)
    return out


def _record_hash(data):
    return "sha256=" + base64.urlsafe_b64encode(bytes.fromhex(sha256(data))).rstrip(b"=").decode("ascii")


def db_site_files(db_site):
    """Every regular file in the driver tree, by relative path -> SHA-256 (bytecode caches excluded)."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(db_site, followlinks=False):
        here = Path(dirpath)
        dirnames[:] = sorted(d for d in dirnames if d != "__pycache__")
        for name in sorted(filenames):
            p = here / name
            if p.is_symlink() or not p.is_file():
                raise KitError(f"{p}: only regular files are permitted in the driver tree")
            out[p.relative_to(db_site).as_posix()] = sha256(p.read_bytes())
    return out


def check_db_site_files(db_site):
    """Every installed file must be listed in its distribution's RECORD with a matching hash, and nothing else
    may be present. Returns (problems, digest of the whole tree). A RECORD is only as trustworthy as the
    install: the tree digest is also pinned at session start and re-checked before every run."""
    db_site = Path(db_site)
    files = db_site_files(db_site)
    recorded, problems = set(), []
    for rec in sorted(db_site.glob("*.dist-info/RECORD")):
        for row in csv.reader(io.StringIO(rec.read_text(encoding="utf-8"))):
            if not row:
                continue
            rel = Path(row[0]).as_posix()
            if rel.startswith("../") or rel.startswith("/") or "/../" in rel:
                problems.append(f"{rec.parent.name}: RECORD path escapes the driver tree: {rel}")
                continue
            if "__pycache__/" in rel:
                continue
            recorded.add(rel)
            if rel not in files:
                problems.append(f"{rel}: listed in RECORD but missing")
            elif len(row) > 1 and row[1]:
                if _record_hash((db_site / rel).read_bytes()) != row[1]:
                    problems.append(f"{rel}: content differs from its RECORD hash")
            elif not rel.endswith(".dist-info/RECORD"):
                problems.append(f"{rel}: RECORD lists no hash")
    extra = sorted(set(files) - recorded)
    if extra:
        problems.append(f"files not installed by any pinned distribution: {extra[:5]}")
    return problems, digest(files)


def _norm(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def requirement_hashes(text):
    """{(normalized name, version): {sha256, ...}} from a hash-locked requirements file."""
    out = {}
    for entry in re.sub(r"\\\n", " ", text).splitlines():
        entry = entry.split("#", 1)[0].strip()
        if not entry:
            continue
        m = re.match(r"([A-Za-z0-9._-]+)==([A-Za-z0-9._+!-]+)\s", entry + " ")
        hashes = set(re.findall(r"--hash=sha256:([0-9a-f]{64})", entry))
        if not m or not hashes:
            raise KitError(f"requirements entry is not pinned and hash-locked: {entry[:60]}")
        out[(_norm(m.group(1)), m.group(2))] = hashes
    return out


PIP_GENERATED = ("INSTALLER", "REQUESTED", "RECORD", "direct_url.json")


def check_db_site_wheels(db_site, wheel_dir, requirements_text):
    """Trusted-artifact verification of the driver tree, independent of its installed RECORD files.

    The chain: the reviewed candidate manifest (in the toolkit's Git) pins ``requirements-db.txt``; that file's
    SHA-256 hashes admit exactly one set of wheels; every installed file must be byte-identical to the member
    of an admitted wheel it came from, and nothing else may be installed except the metadata pip writes.
    Bytecode is refused (install with ``--no-compile``): it would run instead of the verified source.
    Returns (problems, digest of the admitted wheels)."""
    problems, expected, admitted = [], {}, {}
    want = requirement_hashes(requirements_text)
    for wheel in sorted(Path(wheel_dir).glob("*.whl")):
        h = sha256(wheel.read_bytes())
        parts = wheel.name[:-4].split("-")
        key = (_norm(parts[0]), parts[1]) if len(parts) >= 5 else None
        if key not in want or h not in want[key]:
            problems.append(f"{wheel.name}: not admitted by the hash-locked requirements")
            continue
        admitted[wheel.name] = h
        with zipfile.ZipFile(wheel) as z:
            for info in z.infolist():
                if info.is_dir():
                    continue
                rel, segs = info.filename, info.filename.split("/")
                if segs[0].endswith(".data"):
                    if len(segs) > 2 and segs[1] in ("purelib", "platlib"):
                        rel = "/".join(segs[2:])
                    else:
                        problems.append(f"{wheel.name}: unsupported data file {info.filename}")
                        continue
                if rel in expected and expected[rel] != sha256(z.read(info)):
                    problems.append(f"{rel}: two admitted wheels disagree")
                expected[rel] = sha256(z.read(info))
    missing = sorted(f"{n}=={v}" for n, v in set(want) - {(_norm(w.split("-")[0]), w.split("-")[1]) for w in admitted})
    if missing:
        problems.append(f"no admitted wheel for {missing}")
    root = Path(db_site)
    installed = {p.relative_to(root).as_posix(): p for p in root.rglob("*") if p.is_file() or p.is_symlink()}
    for rel, p in sorted(installed.items()):
        if p.is_symlink():
            problems.append(f"{rel}: symbolic link in the driver tree")
        elif rel in expected:
            if rel.endswith(".dist-info/RECORD"):
                continue
            if sha256(p.read_bytes()) != expected[rel]:
                problems.append(f"{rel}: differs from its admitted wheel")
        elif not (len(rel.split("/")) == 2 and rel.split("/")[0].endswith(".dist-info")
                  and rel.split("/")[1] in PIP_GENERATED):
            problems.append(f"{rel}: not from an admitted wheel")
    for rel in sorted(set(expected) - set(installed)):
        if not rel.endswith(".dist-info/RECORD"):
            problems.append(f"{rel}: missing from the driver tree")
    return problems, digest(admitted)


def tree_digest(roots, exclude=("site-packages", "dist-packages", "__pycache__")):
    """Digest of every regular file under each root (the interpreter's standard library)."""
    files = {}
    for root in sorted({str(Path(r).resolve()) for r in roots}):
        for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
            dirnames[:] = sorted(d for d in dirnames if d not in exclude)
            for name in sorted(filenames):
                p = Path(dirpath) / name
                if p.is_file() and not p.is_symlink():
                    files[f"{root}|{p.relative_to(root).as_posix()}"] = sha256(p.read_bytes())
    return digest(files), len(files)


def check_db_site(db_site, candidate_root):
    """The database driver tree: outside both checkouts, exactly the hash-locked requirement versions."""
    db_site = Path(db_site)
    if not db_site.is_dir():
        return [f"{db_site}: database driver directory missing"]
    problems = []
    if inside(db_site, candidate_root):
        problems.append("database driver directory is inside the candidate checkout")
    wanted = {}
    for line in (Path(candidate_root) / "requirements-db.txt").read_text(encoding="utf-8").splitlines():
        m = re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([A-Za-z0-9.+!_-]+)", line.strip())
        if m:
            wanted[re.sub(r"[-_.]+", "_", m.group(1)).lower()] = m.group(2)
    found = {}
    for d in db_site.glob("*.dist-info"):
        name, _, version = d.name[:-len(".dist-info")].rpartition("-")
        found[re.sub(r"[-_.]+", "_", name).lower()] = version
    if found != wanted:
        problems.append(f"database driver tree {sorted(found.items())} differs from requirements-db.txt "
                        f"{sorted(wanted.items())}")
    if any(db_site.glob("cloud_autopsy*")):
        problems.append("database driver directory contains a cloud_autopsy package")
    try:
        problems += check_db_site_files(db_site)[0]
    except KitError as exc:
        problems.append(str(exc))
    return problems


def verify_candidate(candidate_root, toolkit_root, manifest, interpreter, db_site=None, db_wheels=None):
    """Every check of protocol section 9 (D7). Returns a report; raises KitError listing every problem.

    Two kinds of integrity are reported separately:
    - ``trusted``: artifacts verified against values a reviewer fixed before the session (today only the driver
      tree, through ``db_wheels``; see check_db_site_wheels);
    - ``integrity`` (session drift): digests of what is present now (interpreter, standard library, driver tree),
      which only show that nothing changed during the session, not that it was right to begin with."""
    candidate_root, toolkit_root = Path(candidate_root).resolve(), Path(toolkit_root).resolve()
    S.validate_candidate_manifest(manifest)
    problems = []
    if inside(candidate_root, toolkit_root) or inside(toolkit_root, candidate_root):
        problems.append("candidate and toolkit checkouts must be separate (neither inside the other)")
    head, tree, status = tree_state(candidate_root)
    if head != manifest["candidate_commit"]:
        problems.append(f"candidate checkout is at {head}, not the pinned {manifest['candidate_commit']}")
    if tree != manifest["candidate_tree"]:
        problems.append("candidate tree hash differs from the manifest")
    if status:
        problems.append(f"candidate checkout is not clean (tracked, untracked or ignored files): {status[:5]}")
    mig_dir = candidate_root / MIGRATIONS
    have = {p.name: sha256(p.read_bytes()) for p in sorted(mig_dir.glob("*.sql"))} if mig_dir.is_dir() else {}
    if have != manifest["migrations"]:
        changed = sorted(k for k in set(have) | set(manifest["migrations"])
                         if have.get(k) != manifest["migrations"].get(k))
        problems.append(f"migration hashes differ from the manifest: {changed}")
    for rel, want in manifest["files"].items():
        p = candidate_root / rel
        if not p.is_file() or sha256(p.read_bytes()) != want:
            problems.append(f"{rel}: differs from the manifest")
    cluster = candidate_root / "deploy/kind/cluster.yaml"
    incident = candidate_root / "deploy/kind/incident.yaml"
    if cluster.is_file() and _image_refs(cluster.read_text(encoding="utf-8")) != [manifest["images"]["kind_node"]]:
        problems.append("kind node image digest differs from the manifest")
    if incident.is_file() and _image_refs(incident.read_text(encoding="utf-8")) != [manifest["images"]["workload"]]:
        problems.append("workload image digest differs from the manifest")
    compose = candidate_root / "db/test/compose.yaml"
    if compose.is_file() and _image_refs(compose.read_text(encoding="utf-8")) != [manifest["images"]["postgres"]]:
        problems.append("PostgreSQL image digest differs from the manifest")
    extra = [db_site] if db_site else []
    trusted = {"db_wheels_sha256": None, "db_site_trusted": False}
    if db_site:
        problems += check_db_site(db_site, candidate_root)
        if db_wheels:
            req = candidate_root / "requirements-db.txt"
            wheel_problems, trusted["db_wheels_sha256"] = check_db_site_wheels(
                db_site, db_wheels, req.read_text(encoding="utf-8") if req.is_file() else "")
            problems += wheel_problems
            trusted["db_site_trusted"] = not wheel_problems
    probe, integrity = None, {}
    if not problems:
        try:
            probe = probe_candidate(interpreter, candidate_root, extra)
            problems += check_probe(probe, candidate_root, manifest, extra)
            exe = Path(interpreter).resolve()
            if Path(probe["executable"]).resolve() != exe:
                problems.append(f"the candidate ran {probe['executable']}, not the interpreter given ({exe})")
            stdlib_sha, stdlib_files = tree_digest(probe["stdlib"])
            integrity = {"interpreter_path": str(exe), "interpreter_sha256": sha256(exe.read_bytes()),
                         "python_version": probe["version"], "stdlib_sha256": stdlib_sha,
                         "stdlib_files": stdlib_files,
                         "db_site_sha256": check_db_site_files(db_site)[1] if db_site else None}
        except (KitError, OSError, ValueError, subprocess.SubprocessError) as exc:
            problems.append(f"candidate probe: {exc}")
    problems += toolkit_process_problems(candidate_root, toolkit_root)
    try:
        toolkit = toolkit_manifest(toolkit_root)
    except KitError as exc:
        problems.append(str(exc))
        toolkit = None
    if problems:
        raise KitError("candidate verification failed: " + "; ".join(problems))
    return {"candidate_commit": head, "candidate_tree": tree, "candidate_manifest_sha256": digest(manifest),
            "toolkit_commit": toolkit["toolkit_commit"], "toolkit_manifest_sha256": digest(toolkit),
            "toolkit_manifest": toolkit, "interpreter": probe["executable"], "python": probe["python"],
            "integrity": integrity, "trusted": trusted,
            "candidate_sys_path": probe["sys_path"], "db_site": str(db_site) if db_site else None,
            "checks": ["separate checkouts", "candidate commit", "candidate tree hash", "clean candidate tree "
                       "(including ignored files)", "migration hashes", "pinned candidate files", "image digests",
                       "profiles and versions", "process flags -I -S -B", "import path", "module origin",
                       "environment allowlist", "interpreter and stdlib digests", "toolkit commit and clean tree",
                       "toolkit process isolation"]
                      + (["database driver tree (versions, RECORD hashes, no extra files)"] if db_site else [])
                      + (["database driver tree against hash-locked wheels (trusted)"] if db_site and db_wheels
                         else [])}


# Fields that must not change between the session-start verification and any later one.
STABLE_KEYS = ("candidate_commit", "candidate_tree", "candidate_manifest_sha256", "toolkit_commit", "trusted",
               "toolkit_manifest_sha256", "interpreter", "integrity", "db_site")


def drift(baseline, report):
    """Verification fields that changed since the session started (empty when stable)."""
    return sorted(k for k in STABLE_KEYS if baseline.get(k) != report.get(k))


def toolkit_process_problems(candidate_root, toolkit_root):
    """The toolkit process itself must not have the engine loaded or importable from either checkout."""
    problems = []
    if any(n == "cloud_autopsy" or n.startswith("cloud_autopsy.") for n in sys.modules):
        problems.append("the toolkit process has imported cloud_autopsy")
    for entry in sys.path:
        if not entry:
            continue
        if inside(entry, candidate_root):
            problems.append(f"toolkit import path includes the candidate checkout: {entry}")
        if inside(entry, Path(toolkit_root) / "src"):
            problems.append(f"toolkit import path includes the toolkit's own product copy: {entry}")
    return problems
