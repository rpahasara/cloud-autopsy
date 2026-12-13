"""CA-MS-03 P9 and P10 against a real disposable PostgreSQL, with genuine OS processes.

Every role here runs as its own ``python -I`` process through ``_role_driver.py``, which adds deterministic
synchronization points (no timing-only waits): the test waits for the process to reach a point, inspects the
database, and then lets it continue, signals it, or kills it with SIGKILL (``Popen.kill``). A killed
process's connection is gone before anything is asserted (its server backend is awaited in
``pg_stat_activity``), and lease expiry is awaited in the database, never slept for.

P10 crash scenarios (FND-008):
  1. worker killed after claiming a job;
  2. worker killed while the adapter is executing the job;
  3. worker killed inside the completion transaction, before COMMIT;
  4. worker killed after COMMIT, before ``complete`` returned (the completion was never recorded by it);
  5. relay killed after delivering an event, before committing its acknowledgement;
  6. worker restarted before and after lease expiry;
  7. several workers recovering expired jobs concurrently, with another tenant's expired job present;
  plus the attempt limit enforced across repeated crashes.
P9 (FND-007): controlled shutdown mid-job and while idle, a bounded exit when the database is unreachable,
and the API role started and stopped as its own process.

Execution and delivery are at-least-once; nothing here shows or claims exactly-once execution.
"""

import json
import os
import queue as pyqueue
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import uuid
from pathlib import Path

import _db

DRIVER = Path(__file__).with_name("_role_driver.py")
VECTORS = _db.REPO / "src" / "cloud_autopsy" / "core" / "vectors"
TYPES = ("k8s.core.pod", "k8s.core.configMap", "k8s.core.node")
OPERATIONS = ("k8s.list_pods", "k8s.list_configmaps", "k8s.list_nodes")
SYNC_TIMEOUT = 90
CRASH_LEASE = "8"  # seconds: long enough that a slow runner cannot let it expire before the kill point

if _db.AVAILABLE:
    from cloud_autopsy.api import grants as G
    from cloud_autopsy.app import roles
    from cloud_autopsy.core import identity as I
    from cloud_autopsy.core import protocol as P
    from cloud_autopsy.core import registry as R
    from cloud_autopsy.db import queue, tenancy


class RoleProcess:
    """One role process under the test's control."""

    def __init__(self, test, fx, role, args, points=(), environ=None):
        env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "CA_PG_HOST": os.environ.get("CA_PG_HOST", "127.0.0.1"),
               "CA_PG_PORT": os.environ.get("CA_PG_PORT", "55432"), "CA_PG_SECRET_DIR": _db.SECRET_DIR,
               "CA_PLATFORM_DATABASE": fx.name, "CA_API_DATABASE": fx.name, "CA_SYNC_POINTS": ",".join(points)}
        env.update(environ or {})
        self.stderr = tempfile.TemporaryFile()
        self.proc = subprocess.Popen([sys.executable, "-I", str(DRIVER), role, *args], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self.stderr, env=env)
        self.lines = pyqueue.Queue()
        threading.Thread(target=self._read, daemon=True).start()
        test.addCleanup(self.cleanup)

    def _read(self):
        for line in self.proc.stdout:
            self.lines.put(json.loads(line))
        self.lines.put(None)

    def wait_sync(self, name, timeout=SYNC_TIMEOUT):
        deadline = time.monotonic() + timeout
        while True:
            try:
                item = self.lines.get(timeout=max(0.1, deadline - time.monotonic()))
            except pyqueue.Empty:
                raise AssertionError(f"timed out waiting for {name}; logs: {self.logs()}") from None
            if item is None:
                raise AssertionError(f"process exited ({self.proc.wait()}) before {name}; logs: {self.logs()}")
            if item["sync"] == name:
                return item
            self.go()

    def go(self):
        self.proc.stdin.write(b"go\n")
        self.proc.stdin.flush()

    def kill(self):
        self.proc.kill()  # SIGKILL on POSIX: no handler, no cleanup, no flush
        self.proc.wait(30)

    def signal(self, signum):
        self.proc.send_signal(signum)

    def finish(self, timeout=SYNC_TIMEOUT):
        """Let the process run to its end (continuing past any point); returns its exit code."""
        deadline = time.monotonic() + timeout
        while True:
            try:
                item = self.lines.get(timeout=max(0.1, deadline - time.monotonic()))
            except pyqueue.Empty:
                raise AssertionError(f"process did not finish; logs: {self.logs()}") from None
            if item is None:
                return self.proc.wait(max(1, deadline - time.monotonic()))
            self.go()

    def logs(self):
        self.stderr.seek(0)
        out = []
        for line in self.stderr.read().decode("utf-8", "replace").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                out.append({"raw": line})
        return out

    def stopped(self):
        return [r for r in self.logs() if r.get("event") == "role_stopped"]

    def cleanup(self):
        if self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait(30)
        for stream in (self.proc.stdin, self.proc.stdout):
            try:
                stream.close()
            except OSError:
                pass
        self.stderr.close()


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
@unittest.skipUnless(os.name == "posix", "the worker role and its adapter runtime support POSIX only")
class ProcessTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.admin = cls.fx.connect("ca_platform_admin")
        cls.app = cls.fx.connect("ca_platform_app")
        cls.worker_db = cls.fx.connect("ca_worker")
        cls.inspector = _db.superuser(cls.fx.name)  # reads only; bypasses RLS to see every tenant's rows
        cls.reg = R.load((VECTORS / "ca-resource-registry-0.1-synthetic.json").read_bytes())
        doc = json.loads((VECTORS / "synthetic-k8s-adapter-manifest.json").read_bytes().decode("utf-8"))
        cls.manifest = P.decode_manifest(doc, cls.reg)

    @classmethod
    def tearDownClass(cls):
        cls.inspector.close()
        cls.fx.close()

    def tenant(self):
        b = I.Binding(str(uuid.uuid4()), str(uuid.uuid4()), "k8s", "kind-synthetic",
                      ("c0ffee00-0000-4000-8000-000000000001",), frozenset({"default", "payments"}))
        tenancy.create_tenant(self.admin, b.tenant_id, "p-" + b.tenant_id[:8])
        tenancy.create_binding(self.admin, b)
        return b

    def enqueue(self, b, key, max_attempts=3):
        job = P.authorize_job(self.manifest, self.reg, b, str(uuid.uuid4()), TYPES, OPERATIONS, ("default", "payments"),
                              limits=dict(self.manifest.limits))
        return queue.enqueue(self.app, b.tenant_id, b.binding_id, "adapter.acquire", key, job.document,
                             max_attempts=max_attempts)[0]

    def worker(self, b, *extra, points=(), lease=CRASH_LEASE, worker_id="worker-a", tenants=None):
        args = [a for t in (tenants or [b.tenant_id]) for a in ("--tenant", t)]
        return RoleProcess(self, self.fx, "worker", [*args, "--worker-id", worker_id, "--lease-seconds", lease,
                                                     "--poll-interval", "0.2", *extra], points)

    def recover(self, b, worker_id="worker-r", tenants=None):
        """A recovery worker that runs until idle and must exit 0."""
        proc = self.worker(b, "--exit-when-idle", lease="60", worker_id=worker_id, tenants=tenants)
        self.assertEqual(proc.finish(), 0, proc.logs())
        return proc

    # --- inspection (superuser, read-only) -----------------------------------------------------------------

    def job(self, job_id):
        row = self.inspector.one("SELECT state::text, attempts, last_error, lease_token::text, lease_owner "
                                 "FROM ca_platform.job WHERE job_id = CAST(:j AS uuid)", j=job_id)
        return {"state": row[0], "attempts": row[1], "error": row[2], "token": row[3], "owner": row[4]}

    def events(self, b):
        return [(str(r[0]), r[1], r[2] is not None, r[3]) for r in self.inspector.run(
            "SELECT job_id, event_type, published_at, publish_attempts FROM ca_platform.outbox_event "
            "WHERE tenant_id = CAST(:t AS uuid) ORDER BY job_id", t=b.tenant_id)]

    def identities(self, b):
        return self.inspector.one("SELECT count(*) FROM ca_platform.resource_identity WHERE tenant_id = CAST(:t AS uuid)",
                                  t=b.tenant_id)[0]

    def wait_backend_gone(self, pid, timeout=30):
        deadline = time.monotonic() + timeout
        while self.inspector.one("SELECT 1 FROM pg_stat_activity WHERE pid = :p", p=pid):
            if time.monotonic() > deadline:
                self.fail(f"backend {pid} of the killed process is still connected")
            time.sleep(0.05)

    def wait_expired(self, job_id, timeout=60):
        deadline = time.monotonic() + timeout
        while not self.inspector.one("SELECT 1 FROM ca_platform.job WHERE job_id = CAST(:j AS uuid) "
                                     "AND state = 'leased' AND lease_expires_at <= clock_timestamp()", j=job_id):
            if time.monotonic() > deadline:
                self.fail("lease did not expire")
            time.sleep(0.1)

    def crash_at(self, proc, point):
        at = proc.wait_sync(point)
        proc.kill()
        self.wait_backend_gone(at["backend_pid"])
        return at

    def assert_stale(self, b, job_id, token, attempts):
        old = queue.ClaimedJob(b.tenant_id, job_id, "adapter.acquire", b.binding_id, {}, attempts, 3, token)
        with self.assertRaises(queue.StaleLease):
            queue.complete(self.worker_db, old, [("acquisition.completed", {"job_id": job_id})])
        with self.assertRaises(queue.StaleLease):
            queue.fail(self.worker_db, old, "late_acknowledgement")

    def assert_recovered(self, b, job_id, attempts=2):
        self.assertEqual({k: v for k, v in self.job(job_id).items() if k in ("state", "attempts", "token")},
                         {"state": "succeeded", "attempts": attempts, "token": None})
        self.assertEqual([(e[0], e[1]) for e in self.events(b) if e[0] == job_id], [(job_id, "acquisition.completed")])
        self.assertEqual(self.identities(b), 5)


class CrashRecoveryTests(ProcessTestCase):
    def test_1_worker_killed_after_claiming_a_job(self):
        b = self.tenant()
        job_id = self.enqueue(b, "crash-after-claim")
        at = self.crash_at(self.worker(b, points=("claimed",)), "claimed")
        self.assertEqual((at["job_id"], at["attempts"]), (job_id, 1))
        state = self.job(job_id)
        self.assertEqual((state["state"], state["attempts"], state["token"]), ("leased", 1, at["lease_token"]))
        self.assertEqual((self.events(b), self.identities(b)), ([], 0))
        self.wait_expired(job_id)
        self.recover(b)
        self.assert_recovered(b, job_id)
        self.assert_stale(b, job_id, at["lease_token"], 1)

    def test_2_worker_killed_while_the_job_is_executing(self):
        b = self.tenant()
        job_id = self.enqueue(b, "crash-during-execution")
        proc = self.worker(b, points=("claimed", "adapter_started"))
        claimed = proc.wait_sync("claimed")
        proc.go()
        at = self.crash_at(proc, "adapter_started")
        # The orphaned adapter has no database credentials or connection; with its input pipe closed it ends.
        deadline = time.monotonic() + 30
        while _alive(at["adapter_pid"]):
            self.assertLess(time.monotonic(), deadline, "the orphaned adapter did not end")
            time.sleep(0.05)
        self.assertEqual(self.job(job_id)["state"], "leased")
        self.assertEqual((self.events(b), self.identities(b)), ([], 0))
        self.wait_expired(job_id)
        self.recover(b)
        self.assert_recovered(b, job_id)
        self.assert_stale(b, job_id, claimed["lease_token"], 1)

    def test_3_worker_killed_inside_the_completion_transaction_before_commit(self):
        b = self.tenant()
        job_id = self.enqueue(b, "crash-before-commit")
        proc = self.worker(b, points=("claimed", "complete_before_commit"))
        claimed = proc.wait_sync("claimed")
        proc.go()
        self.crash_at(proc, "complete_before_commit")
        # Identities and the event were written in that transaction; none survives the lost connection.
        state = self.job(job_id)
        self.assertEqual((state["state"], state["attempts"], state["token"]), ("leased", 1, claimed["lease_token"]))
        self.assertEqual((self.events(b), self.identities(b)), ([], 0))
        self.wait_expired(job_id)
        self.recover(b)
        self.assert_recovered(b, job_id)
        self.assert_stale(b, job_id, claimed["lease_token"], 1)

    def test_4_worker_killed_after_commit_before_recording_the_completion(self):
        b = self.tenant()
        job_id = self.enqueue(b, "crash-after-commit")
        proc = self.worker(b, points=("claimed", "complete_after_commit"))
        claimed = proc.wait_sync("claimed")
        proc.go()
        self.crash_at(proc, "complete_after_commit")
        self.assertFalse([r for r in proc.logs() if r.get("event") == "job_processed"])  # never recorded by it
        self.assert_recovered(b, job_id, attempts=1)  # committed effects are intact
        recovery = self.recover(b)
        self.assertEqual(recovery.stopped()[-1]["work_done"], 0)  # nothing to redo: the job is not run again
        self.assert_recovered(b, job_id, attempts=1)
        self.assert_stale(b, job_id, claimed["lease_token"], 1)

    def test_5_relay_killed_after_delivery_before_acknowledgement(self):
        b = self.tenant()
        job_id = self.enqueue(b, "relay-crash")
        self.recover(b)
        consumer = Path(tempfile.mkdtemp(prefix="ca-relay-consumer-")) / "events.jsonl"
        relay_args = ["--tenant", b.tenant_id, "--consumer-file", str(consumer), "--poll-interval", "0.2"]
        first = RoleProcess(self, self.fx, "relay", relay_args, ("relay_before_commit",))
        at = first.wait_sync("relay_before_commit")  # delivered durably, acknowledgement not yet committed
        rival = RoleProcess(self, self.fx, "relay", [*relay_args, "--exit-when-idle"])  # same consumer file
        self.assertEqual(rival.finish(), roles.EXIT_CONFIG, rival.logs())  # single writer: refused
        self.assertTrue([r for r in rival.logs() if r.get("event") == "configuration_error"
                         and r.get("reason") == "consumer_in_use"])  # CA-AIR-003 OBS-02: a code, not the message
        first.kill()
        self.wait_backend_gone(at["backend_pid"])
        self.assertEqual(self.events(b), [(job_id, "acquisition.completed", False, 0)])  # acknowledgement rolled back
        delivered = roles.read_consumer(consumer)
        self.assertEqual([(d["job_id"], d["duplicate"]) for d in delivered], [(job_id, False)])
        second = RoleProcess(self, self.fx, "relay", [*relay_args, "--exit-when-idle"])
        self.assertEqual(second.finish(), 0, second.logs())
        self.assertEqual(self.events(b), [(job_id, "acquisition.completed", True, 1)])
        delivered = roles.read_consumer(consumer)
        self.assertEqual([(d["job_id"], d["duplicate"]) for d in delivered], [(job_id, False), (job_id, True)])
        self.assertEqual(len({d["event_id"] for d in delivered if not d["duplicate"]}), 1)  # applied once
        summary = [r for r in second.logs() if r.get("event") == "consumer_summary"][-1]
        self.assertEqual((summary["applied"], summary["duplicates"]), (1, 1))
        third = RoleProcess(self, self.fx, "relay", [*relay_args, "--exit-when-idle"])
        self.assertEqual(third.finish(), 0)
        self.assertEqual(len(roles.read_consumer(consumer)), 2)  # published events are not delivered again
        self.assertNotIn(b.tenant_id, consumer.read_text(encoding="utf-8"))

    def test_6_worker_restarted_before_and_after_lease_expiry(self):
        b = self.tenant()
        job_id = self.enqueue(b, "restart")
        at = self.crash_at(self.worker(b, points=("claimed",), worker_id="worker-a"), "claimed")
        early = self.worker(b, "--exit-when-idle", worker_id="worker-a", lease="60")  # same identity, lease still live
        self.assertEqual(early.finish(), 0, early.logs())
        self.assertEqual(early.stopped()[-1]["work_done"], 0)
        state = self.job(job_id)
        self.assertEqual((state["state"], state["attempts"], state["token"]), ("leased", 1, at["lease_token"]))
        self.wait_expired(job_id)
        later = self.worker(b, "--exit-when-idle", worker_id="worker-a", lease="60")
        self.assertEqual(later.finish(), 0, later.logs())
        self.assertEqual(later.stopped()[-1]["work_done"], 1)
        self.assert_recovered(b, job_id)
        self.assert_stale(b, job_id, at["lease_token"], 1)

    def test_7_concurrent_recovery_by_several_workers_stays_inside_the_tenant(self):
        a, other = self.tenant(), self.tenant()
        jobs = [self.enqueue(a, f"many-{n}") for n in range(6)]
        other_job = self.enqueue(other, "other-tenant")
        crashing = [self.worker(a, points=("claimed",), worker_id=f"crash-{n}", lease="12") for n in range(6)]
        crashing.append(self.worker(other, points=("claimed",), worker_id="crash-other", lease="12"))
        claims = [p.wait_sync("claimed") for p in crashing]
        self.assertEqual(sorted(c["job_id"] for c in claims), sorted(jobs + [other_job]))  # one job each
        for proc, at in zip(crashing, claims):
            proc.kill()
            self.wait_backend_gone(at["backend_pid"])
        for job_id in jobs + [other_job]:
            self.wait_expired(job_id)
        recovering = [self.worker(a, "--exit-when-idle", worker_id=f"recover-{n}", lease="60") for n in range(3)]
        self.assertEqual([p.finish() for p in recovering], [0, 0, 0])
        self.assertEqual(sum(p.stopped()[-1]["work_done"] for p in recovering), 6)
        for job_id in jobs:
            self.assertEqual(self.job(job_id)["state"], "succeeded")
            self.assertEqual(self.job(job_id)["attempts"], 2)
        self.assertEqual(sorted(e[0] for e in self.events(a)), sorted(jobs))  # exactly one event per job
        self.assertEqual(self.job(other_job)["state"], "leased")  # another tenant's expired job is not touched
        self.assertEqual((self.events(other), self.identities(other)), ([], 0))
        self.recover(other, worker_id="recover-other")
        self.assert_recovered(other, other_job)
        for proc, at in zip(crashing, claims):
            tenant = other if at["job_id"] == other_job else a
            self.assert_stale(tenant, at["job_id"], at["lease_token"], 1)

    def test_attempt_limit_is_enforced_across_repeated_crashes(self):
        b = self.tenant()
        job_id = self.enqueue(b, "limit", max_attempts=2)
        for attempt in (1, 2):
            at = self.crash_at(self.worker(b, points=("claimed",), worker_id=f"crash-{attempt}"), "claimed")
            self.assertEqual(at["attempts"], attempt)
            self.wait_expired(job_id)
        proc = self.recover(b)
        self.assertEqual(proc.stopped()[-1]["work_done"], 0)
        state = self.job(job_id)
        self.assertEqual((state["state"], state["attempts"], state["error"]),
                         ("failed", 2, "lease_expired_attempts_exhausted"))  # failed visibly, not lost
        self.assertEqual((self.events(b), self.identities(b)), ([], 0))


class ShutdownTests(ProcessTestCase):
    def test_sigterm_mid_job_finishes_that_job_and_claims_nothing_new(self):
        b = self.tenant()
        jobs = [self.enqueue(b, f"graceful-{n}") for n in range(3)]
        proc = self.worker(b, points=("adapter_started",), lease="60")
        proc.wait_sync("adapter_started")
        proc.signal(signal.SIGTERM)
        proc.go()
        self.assertEqual(proc.finish(), 0, proc.logs())
        events = [r.get("event") for r in proc.logs()]
        self.assertIn("shutdown_requested", events)
        self.assertEqual(proc.stopped()[-1]["work_done"], 1)
        states = sorted((self.job(j)["state"], self.job(j)["attempts"]) for j in jobs)
        self.assertEqual(states, [("queued", 0), ("queued", 0), ("succeeded", 1)])

    def test_sigterm_while_idle_stops_promptly(self):
        b = self.tenant()
        proc = self.worker(b, points=("connected",), lease="60")
        proc.wait_sync("connected")
        proc.go()
        proc.signal(signal.SIGTERM)
        start = time.monotonic()
        self.assertEqual(proc.finish(timeout=30), 0)
        self.assertLess(time.monotonic() - start, 10)

    def test_unreachable_database_exits_after_bounded_retries(self):
        b = self.tenant()
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            closed_port = s.getsockname()[1]
        proc = RoleProcess(self, self.fx, "worker", ["--tenant", b.tenant_id, "--max-db-failures", "3",
                                                     "--backoff-cap", "0.5"], environ={"CA_PG_PORT": str(closed_port)})
        start = time.monotonic()
        self.assertEqual(proc.finish(timeout=60), roles.EXIT_DB_UNAVAILABLE)
        self.assertLess(time.monotonic() - start, 30)
        unavailable = [r for r in proc.logs() if r.get("event") == "database_unavailable"]
        self.assertEqual(len(unavailable), 3)
        text = json.dumps(proc.logs())
        password = (Path(_db.SECRET_DIR) / "ca_worker.password").read_text(encoding="ascii").strip()
        self.assertNotIn(password, text)

    def test_relay_role_uses_the_relay_database_role_only(self):
        b = self.tenant()
        consumer = Path(tempfile.mkdtemp(prefix="ca-relay-consumer-")) / "events.jsonl"
        proc = RoleProcess(self, self.fx, "relay", ["--tenant", b.tenant_id, "--consumer-file", str(consumer),
                                                    "--exit-when-idle"], ("connected",))
        at = proc.wait_sync("connected")
        user = self.inspector.one("SELECT usename::text, application_name FROM pg_stat_activity WHERE pid = :p",
                                  p=at["backend_pid"])
        self.assertEqual(tuple(user), ("ca_relay", "cloud-autopsy-relay"))
        proc.go()
        self.assertEqual(proc.finish(), 0)

    def test_api_role_refuses_unexpected_database_identities_before_serving(self):
        """Final integration gate, finding A: the API role checks its database identity like the other roles."""
        directory = Path(tempfile.mkdtemp(prefix="ca-api-role-"))
        record, _ = G.issue({"none": [str(uuid.uuid4())]})
        grants = directory / "grants.json"
        G.write_private(grants, json.dumps(record).encode("utf-8"))
        name = self.fx.name
        changes = {  # (break, restore): run as the superuser inspector on this disposable cluster only
            "database_identity_bypasses_rls": ("ALTER ROLE ca_engine BYPASSRLS", "ALTER ROLE ca_engine NOBYPASSRLS"),
            "database_identity_not_read_only": (f"ALTER ROLE ca_engine IN DATABASE {name} SET default_transaction_read_only = 'off'",
                          f"ALTER ROLE ca_engine IN DATABASE {name} SET default_transaction_read_only = 'on'"),
        }
        for reason, (change, restore) in changes.items():
            with self.subTest(identity=reason):
                self.inspector.run(change)
                try:
                    proc = RoleProcess(self, self.fx, "api", ["--grants", str(grants), "--port", "0"])
                    self.assertEqual(proc.finish(), roles.EXIT_CONFIG, proc.logs())
                finally:
                    self.inspector.run(restore)
                logs = proc.logs()
                self.assertFalse([r for r in logs if r.get("event") in ("role_started", "api_request")])
                self.assertTrue([r for r in logs if r.get("event") == "configuration_error"
                                 and r.get("reason") == reason], logs)  # CA-AIR-003 OBS-02: exact code
                deadline = time.monotonic() + 30  # the rejected connection is closed
                while self.inspector.one("SELECT 1 FROM pg_stat_activity WHERE application_name = 'cloud-autopsy-api'"):
                    self.assertLess(time.monotonic(), deadline)
                    time.sleep(0.05)
        self.assertEqual(self.inspector.one("SELECT rolbypassrls FROM pg_roles WHERE rolname = 'ca_engine'")[0], False)

    def test_api_role_starts_on_loopback_and_stops_on_sigterm(self):
        directory = Path(tempfile.mkdtemp(prefix="ca-api-role-"))
        record, _ = G.issue({"none": [str(uuid.uuid4())]})
        grants = directory / "grants.json"
        G.write_private(grants, json.dumps(record).encode("utf-8"))
        proc = RoleProcess(self, self.fx, "api", ["--grants", str(grants), "--port", "0"])
        deadline = time.monotonic() + 60
        started = []
        while not started:
            self.assertLess(time.monotonic(), deadline, proc.logs())
            started = [r for r in proc.logs() if r.get("event") == "role_started"]
            time.sleep(0.05)
        self.assertEqual(started[0]["host"], "127.0.0.1")
        import http.client
        con = http.client.HTTPConnection("127.0.0.1", started[0]["port"], timeout=10)
        con.request("GET", "/healthz")
        self.assertEqual(con.getresponse().status, 200)
        con.close()
        proc.signal(signal.SIGTERM)
        self.assertEqual(proc.finish(timeout=30), 0)
        requests = [r for r in proc.logs() if r.get("event") == "api_request"]
        self.assertEqual([(r["route"], r["status"]) for r in requests], [("/healthz", 200)])


def _alive(pid):
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii") as fh:
            return fh.read().split(")")[-1].split()[0] != "Z"
    except FileNotFoundError:
        return False
    except OSError:
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True


if __name__ == "__main__":
    unittest.main()
