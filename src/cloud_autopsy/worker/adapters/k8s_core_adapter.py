"""Entry point of the first-party Kubernetes adapter in the worker runtime (CA-MS-05). Synthetic only.

``argv[1]`` is ``fixture`` and ``argv[2]`` names a checked-in recorded synthetic fixture; both come only from
the runtime's approved entry-point table, never from a manifest, job or payload. The adapter reads one
``ca-adapter-protocol/0.2`` job document from standard input and writes one result document to standard
output. It opens no socket: the fixture transport answers from the fixture file, so the adapter runs
unchanged inside the isolation prototype, whose seccomp filter denies sockets. Live acquisition is not
available here; it is the outbound-only agent's job (``cloud_autopsy.agent``).

Standard library only. The interpreter runs with ``-I``, which leaves the script directory off
``sys.path``; the directory of this file (``worker/adapters``, read-only under isolation) is added
explicitly, and ``__package__`` names the ``k8s_adapter`` package next to it, so that a relative import
loads that package and nothing else (no product package is imported or readable under isolation).
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__package__ = "k8s_adapter"  # noqa: A001 - resolve the relative import below against the sibling package

from . import adapter, fixtures  # noqa: E402

MAX_JOB_BYTES = 1_048_576


def main(argv):
    if len(argv) != 3 or argv[1] != "fixture":
        sys.stderr.write("usage: k8s_core_adapter.py fixture <name>\n")
        return 2
    data = sys.stdin.buffer.read(MAX_JOB_BYTES + 1)
    if len(data) > MAX_JOB_BYTES:
        return 3
    job = json.loads(data.decode("utf-8"))
    clock = fixtures.FakeClock()
    transport = fixtures.FixtureTransport(fixtures.load(argv[2]), clock)
    result = adapter.acquire(job, transport, clock, clock.sleep)
    sys.stdout.buffer.write(adapter.encode(result))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
