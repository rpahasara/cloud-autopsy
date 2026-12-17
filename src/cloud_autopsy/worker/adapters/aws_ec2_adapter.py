"""Entry point of the first-party AWS EC2 adapter in the worker runtime (CA-MS-06 Tier 1 synthetic stage).

``argv[1]`` is ``fixture`` and ``argv[2]`` names a checked-in synthetic fixture; both come only from the
runtime's approved entry-point table, never from a manifest, job or payload. The adapter reads one
``ca-adapter-protocol/0.2`` job document from standard input and writes one result document to standard
output. It opens no socket and holds no credential: the fixture transport answers from the fixture file, so
the adapter runs unchanged inside the isolation prototype, whose seccomp filter denies sockets. **There is no
live AWS transport**: no SDK, no endpoint, no signing and no credential exchange exist in this stage.

Standard library only. As for the Kubernetes adapter, the interpreter runs with ``-I``; the directory of this
file is added explicitly and ``__package__`` names the sibling ``aws_adapter`` package, so that a relative
import loads that package and nothing else.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
__package__ = "aws_adapter"  # noqa: A001 - resolve the relative import below against the sibling package

from . import adapter, transport  # noqa: E402

MAX_JOB_BYTES = 1_048_576


def main(argv):
    if len(argv) != 3 or argv[1] != "fixture":
        sys.stderr.write("usage: aws_ec2_adapter.py fixture <name>\n")
        return 2
    data = sys.stdin.buffer.read(MAX_JOB_BYTES + 1)
    if len(data) > MAX_JOB_BYTES:
        return 3
    job = json.loads(data.decode("utf-8"))
    clock = transport.FakeClock()
    result = adapter.acquire(job, transport.FixtureTransport(transport.load(argv[2]), clock), clock, clock.sleep)
    sys.stdout.buffer.write(adapter.encode(result))
    sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
