"""Test-only launcher: runs a real platform role process (``cloud_autopsy.app.roles.main``) with deterministic
synchronization points, for the CA-MS-03 P10 crash and shutdown tests. Nothing here is product code.

The points are named in ``CA_SYNC_POINTS`` (comma separated). At a point the process writes one JSON line
``{"sync": <name>, "backend_pid": ..., ...}`` to standard output and blocks until the test writes ``go``;
the test may instead kill the process there. Points:

* ``connected``: a database connection was opened (``backend_pid`` is its server process);
* ``claimed``: ``queue.claim`` returned a job (committed lease; ``job_id``, ``lease_token``, ``attempts``);
* ``adapter_started``: the adapter subprocess was spawned and the job is executing (``adapter_pid``);
* ``complete_before_commit`` / ``complete_after_commit``: inside ``queue.complete``, just before the COMMIT
  is sent, and after the server confirmed it but before ``complete`` returns to the worker;
* ``relay_before_commit``: inside ``queue.relay``, after every event of the batch was delivered to the
  consumer and marked, just before the COMMIT.

The points wrap library functions in this process only; the role code itself is unchanged.
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from cloud_autopsy.app import roles  # noqa: E402
from cloud_autopsy.db import adapter, queue  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

POINTS = frozenset(p for p in os.environ.get("CA_SYNC_POINTS", "").split(",") if p)
STATE = {"backend_pid": None, "in": None}


def sync(name, **info):
    if name not in POINTS:
        return
    sys.stdout.write(json.dumps({"sync": name, "backend_pid": STATE["backend_pid"], **info}) + "\n")
    sys.stdout.flush()
    if sys.stdin.readline().strip() != "go":  # end of input: the test is gone
        os._exit(99)


_connector = roles.connector


def connector(role, environ, timeout=10, refuse=None):
    connect = _connector(role, environ, timeout, refuse)

    def wrapped():
        db = connect()
        STATE["backend_pid"] = db.one("SELECT pg_backend_pid()")[0]
        sync("connected")
        return db
    return wrapped


_claim = queue.claim


def claim(*args, **kwargs):
    jobs = _claim(*args, **kwargs)
    for job in jobs:
        sync("claimed", job_id=job.job_id, lease_token=job.lease_token, attempts=job.attempts)
    return jobs


def _scoped(name, original):
    def wrapped(db, *args, **kwargs):
        job = args[0] if name == "complete" and args else None
        STATE["in"] = (name, getattr(job, "job_id", None))
        try:
            return original(db, *args, **kwargs)
        finally:
            STATE["in"] = None
    return wrapped


_run = adapter.Database.run


def run(self, sql, **params):
    scope = STATE["in"]
    if scope is None or sql != "COMMIT":
        return _run(self, sql, **params)
    sync(f"{scope[0]}_before_commit", job_id=scope[1])
    rows = _run(self, sql, **params)
    sync(f"{scope[0]}_after_commit", job_id=scope[1])
    return rows


_Popen = RT.subprocess.Popen


class Popen(_Popen):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        sync("adapter_started", adapter_pid=self.pid)


roles.connector = connector
queue.claim = claim
queue.complete = _scoped("complete", queue.complete)
queue.relay = _scoped("relay", queue.relay)
adapter.Database.run = run
RT.subprocess.Popen = Popen

if __name__ == "__main__":
    sys.exit(roles.main(sys.argv[1:]))
