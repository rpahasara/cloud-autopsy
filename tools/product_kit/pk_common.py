"""CA-P2-007c product kit: shared helpers (Python standard library only).

Strict JSON, canonical digests, exclusive record creation, identifier checks, field-level schema checks and Git
helpers. Nothing here imports the product (``cloud_autopsy``): the kit reaches the pinned candidate only across a
process boundary (pk_candidate.py).
"""

import hashlib
import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

KIT_VERSION = "ca-product-kit/0.4-product"
PROTOCOL = "docs/phase2/ca-p2-007/ca-p2-007c-protocol.md"
EXAMPLE_LABEL = "INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT"
INTERNAL_LABEL = "INTERNAL VALIDATION — NOT INDEPENDENT"
HELD_OUT_LABEL = "HELD OUT — SEALED"
SAFE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", re.ASCII)
SHA40 = re.compile(r"[0-9a-f]{40}", re.ASCII)
SHA64 = re.compile(r"[0-9a-f]{64}", re.ASCII)
UTC = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", re.ASCII)


class KitError(Exception):
    """Any refusal. The kit stops; it never repairs, retries or silently continues."""


def now_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def digest(value):
    return sha256(canonical(value))


def strict_json(data, label):
    """Parse JSON bytes; refuse non-UTF-8, a BOM, duplicate keys, floats and NaN/Infinity."""
    def pairs(items):
        obj = {}
        for key, value in items:
            if key in obj:
                raise KitError(f"{label}: duplicate key {key!r}")
            obj[key] = value
        return obj

    def no_float(text):
        raise KitError(f"{label}: float not permitted ({text})")

    def no_constant(text):
        raise KitError(f"{label}: non-finite constant not permitted ({text})")

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise KitError(f"{label}: not UTF-8") from None
    if text.startswith("\ufeff"):
        raise KitError(f"{label}: byte-order mark not permitted")
    try:
        return json.loads(text, object_pairs_hook=pairs, parse_float=no_float, parse_constant=no_constant)
    except json.JSONDecodeError as exc:
        raise KitError(f"{label}: malformed JSON: {exc}") from None


def load_json(path, label=None):
    path = Path(path)
    return strict_json(path.read_bytes(), label or str(path))


def write_exclusive(path, data):
    """Create ``path`` exclusively and durably; an existing file is never replaced."""
    if isinstance(data, (dict, list)):
        data = (json.dumps(data, indent=1, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(path, flags, 0o600)
    except FileExistsError:
        raise KitError(f"{path}: already exists; the kit never overwrites a record") from None
    with os.fdopen(fd, "wb") as fh:
        fh.write(data)
        fh.flush()
        os.fsync(fh.fileno())
    return path


def mkdir_exclusive(path):
    try:
        Path(path).mkdir(parents=False, exist_ok=False)
    except FileExistsError:
        raise KitError(f"{path}: already exists; the kit never reuses an output directory") from None
    return Path(path)


def safe_id(value, what):
    if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
        raise KitError(f"{what}: {value!r} is not a safe identifier ({SAFE_ID.pattern})")
    return value


# ---- field-level schema checks -------------------------------------------------------------------------------

def fields(doc, required, where, optional=()):
    """``doc`` is an object with exactly the ``required`` keys plus any of ``optional``; nothing else."""
    if type(doc) is not dict:
        raise KitError(f"{where}: must be an object")
    allowed = set(required) | set(optional)
    extra = sorted(set(doc) - allowed)
    missing = sorted(set(required) - set(doc))
    if extra:
        raise KitError(f"{where}: unknown field(s) {extra}")
    if missing:
        raise KitError(f"{where}: missing field(s) {missing}")
    return doc


def is_type(value, kind, where, nullable=False):
    if value is None and nullable:
        return value
    if kind is int:
        ok = type(value) is int
    else:
        ok = type(value) is kind
    if not ok:
        raise KitError(f"{where}: must be {'null or ' if nullable else ''}{kind.__name__}")
    return value


def nonempty_str(value, where, pattern=None, nullable=False):
    if value is None and nullable:
        return value
    if not isinstance(value, str) or not value.strip():
        raise KitError(f"{where}: must be a non-empty string")
    if pattern is not None and not re.fullmatch(pattern, value):
        raise KitError(f"{where}: {value!r} does not match {pattern}")
    return value


def one_of(value, allowed, where):
    if value not in allowed:
        raise KitError(f"{where}: {value!r} is not one of {sorted(allowed)}")
    return value


def int_range(value, lo, hi, where, nullable=False):
    if value is None and nullable:
        return value
    if type(value) is not int or not lo <= value <= hi:
        raise KitError(f"{where}: must be an integer in [{lo}, {hi}]")
    return value


def hex64(value, where, nullable=False):
    if value is None and nullable:
        return value
    if not isinstance(value, str) or not SHA64.fullmatch(value):
        raise KitError(f"{where}: must be 64 lowercase hex characters")
    return value


def hex40(value, where):
    if not isinstance(value, str) or not SHA40.fullmatch(value):
        raise KitError(f"{where}: must be a full 40-hex commit SHA")
    return value


def utc(value, where, nullable=False):
    if value is None and nullable:
        return value
    if not isinstance(value, str) or not UTC.fullmatch(value):
        raise KitError(f"{where}: must be a UTC timestamp YYYY-MM-DDTHH:MM:SSZ")
    return value


def bool_or_null(value, where):
    if value is not None and type(value) is not bool:
        raise KitError(f"{where}: must be true, false or null")
    return value


# ---- Git and paths -------------------------------------------------------------------------------------------

def git_work_tree(path):
    """The enclosing Git work tree of ``path``, or None (a ``.git`` file or directory marks one)."""
    path = Path(path).resolve()
    for parent in (path, *path.parents):
        if (parent / ".git").exists():
            return parent
    return None


def require_outside_git(path, what):
    tree = git_work_tree(path)
    if tree is not None:
        raise KitError(f"{what} must be kept outside every Git work tree (found {tree})")


def inside(child, parent):
    child, parent = Path(child).resolve(), Path(parent).resolve()
    return child == parent or parent in child.parents


def git(root, *args, check=True):
    """Run git with a minimal environment (no user or system config can redirect it)."""
    env = {"PATH": os.environ.get("PATH", ""), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull,
           "HOME": os.environ.get("HOME", os.environ.get("USERPROFILE", "")), "LC_ALL": "C"}
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", "")
    done = subprocess.run(["git", "-C", str(root), *args], capture_output=True, env=env)
    if check and done.returncode != 0:
        raise KitError(f"git {' '.join(args)} failed in {root}: {done.stderr.decode('utf-8', 'replace')[:300]}")
    return done.stdout.decode("utf-8", "replace")


def tree_state(root):
    """(HEAD commit, HEAD tree, porcelain status including untracked and ignored files)."""
    head = git(root, "rev-parse", "HEAD").strip()
    tree = git(root, "rev-parse", "HEAD^{tree}").strip()
    status = git(root, "status", "--porcelain=v1", "--untracked-files=all", "--ignored=matching")
    return head, tree, [line for line in status.splitlines() if line.strip()]


def freeze_dir(root, role):
    """Hash every regular file under ``root`` (links and special files are refused)."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise KitError(f"{root}: not a plain directory")
    files = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        here = Path(dirpath)
        for name in dirnames:
            if (here / name).is_symlink():
                raise KitError(f"{here / name}: links are not permitted")
        dirnames.sort()
        for name in sorted(filenames):
            path = here / name
            if path.is_symlink() or not path.is_file():
                raise KitError(f"{path}: only regular files are permitted")
            data = path.read_bytes()
            files.append({"path": path.relative_to(root).as_posix(), "size": len(data), "sha256": sha256(data)})
    files.sort(key=lambda f: f["path"])
    return {"role": role, "files": files, "aggregate_sha256": digest({"role": role, "files": files})}


def verify_freeze(record, root):
    """Differences between ``root`` and a freeze record (empty when identical)."""
    actual = freeze_dir(root, record["role"])
    want = {f["path"]: f for f in record["files"]}
    have = {f["path"]: f for f in actual["files"]}
    problems = [f"missing:{p}" for p in sorted(set(want) - set(have))]
    problems += [f"unexpected:{p}" for p in sorted(set(have) - set(want))]
    problems += [f"changed:{p}" for p in sorted(set(want) & set(have)) if want[p] != have[p]]
    if digest({"role": record["role"], "files": record["files"]}) != record["aggregate_sha256"]:
        problems.append("record_aggregate_mismatch")
    return problems
