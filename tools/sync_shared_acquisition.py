"""Verify, or explicitly synchronize, the adapter copy of the shared acquisition primitives (G13). Developer use.

    python -I tools/sync_shared_acquisition.py            # verify only (the default): never modifies a file
    python -I tools/sync_shared_acquisition.py --write    # copy the canonical source over the adapter copy

The canonical source is ``src/cloud_autopsy/contracts/k8s_acquisition.py``. The isolated adapter cannot import
the contracts package (its Landlock read set is ``worker/adapters`` only), so it carries a byte-identical copy at
``src/cloud_autopsy/worker/adapters/k8s_adapter/k8s_acquisition.py`` (owner disposition, G13 corrections GO).
This tool only compares or copies bytes: it imports neither file, performs no network access, and is not used
by any product code path, CI job or deployment. The required CI check remains the equality test in
``tests/contracts/test_k8s_acquisition.py``; this tool does not replace it.

Exit status: 0 identical (or synchronized), 1 different (verify mode), 2 a file is missing or malformed.
"""

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = Path("src/cloud_autopsy/contracts/k8s_acquisition.py")
COPY = Path("src/cloud_autopsy/worker/adapters/k8s_adapter/k8s_acquisition.py")


def git_blob_sha(data):
    """The Git blob SHA-1 of ``data`` (what ``git hash-object`` prints)."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def describe(data):
    return {"git_blob": git_blob_sha(data), "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--write", action="store_true", help="copy the canonical source over the adapter copy")
    args = parser.parse_args(argv)
    source, copy = Path(root) / SOURCE, Path(root) / COPY
    if not source.is_file():
        print(f"missing canonical source: {SOURCE.as_posix()}", file=sys.stderr)
        return 2
    data = source.read_bytes()
    if b"\r" in data:
        print("canonical source must use LF line endings", file=sys.stderr)
        return 2
    current = copy.read_bytes() if copy.is_file() else None
    src = describe(data)
    print(f"source {SOURCE.as_posix()}: git blob {src['git_blob']}, sha256 {src['sha256']}, {src['bytes']} bytes")
    if current is not None:
        cur = describe(current)
        print(f"copy   {COPY.as_posix()}: git blob {cur['git_blob']}, sha256 {cur['sha256']}, {cur['bytes']} bytes")
    else:
        print(f"copy   {COPY.as_posix()}: missing")
    if current == data:
        print("identical")
        return 0
    if not args.write:
        print("DIFFERENT: run with --write to copy the canonical source (never edit the copy alone)")
        return 1 if current is not None else 2
    copy.write_bytes(data)
    print("synchronized: the adapter copy now equals the canonical source")
    return 0


if __name__ == "__main__":
    sys.exit(main())
