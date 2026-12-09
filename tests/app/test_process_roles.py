"""CA-MS-03 P9 (FND-007): separately runnable process roles, offline parts.

Configuration validation, bounded polling and database-failure handling, controlled shutdown (no new work
once a stop is requested), the idempotent local test consumer, and the adapter subprocess receiving no
database credentials or descriptors. The PostgreSQL parts (real role processes, graceful termination
mid-job, crash recovery) are in tests/integration/test_platform_processes_db.py.
"""

import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.app import roles  # noqa: E402
from cloud_autopsy.core.observability import Observer  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

TENANT = "a1111111-1111-4111-8111-11111111111a"
OTHER = "b2222222-2222-4222-8222-22222222222b"
SENTINEL = "Pw-SENTINEL-0123456789abcdefABCDEF"


class FakeDbError(Exception):
    def __init__(self, sqlstate):
        super().__init__(sqlstate)
        self.sqlstate = sqlstate


class FakeDb:
    closed = 0

    def close(self):
        FakeDb.closed += 1


def secret_dir(test):
    directory = Path(tempfile.mkdtemp(prefix="ca-role-secrets-"))
    test.addCleanup(lambda: [p.unlink() for p in directory.iterdir()] and None or directory.rmdir())
    for role in ("ca_worker", "ca_relay", "ca_engine"):
        (directory / f"{role}.password").write_text(SENTINEL, encoding="ascii")
    return directory


def run_main(argv, environ):
    lines = []
    code = roles.main(argv, environ=environ, sink=lines.append)
    return code, [json.loads(line) for line in lines]


class ConfigurationTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        if hasattr(signal, "SIGTERM"):
            self.addCleanup(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))

    def env(self):
        return {"CA_PG_SECRET_DIR": str(secret_dir(self)), "CA_PLATFORM_DATABASE": "ca_test", "CA_PG_PORT": "1"}

    def refused(self, argv, environ=None, reason=None):
        code, logs = run_main(argv, self.env() if environ is None else environ)
        self.assertEqual(code, roles.EXIT_CONFIG, logs)
        self.assertEqual(logs[-1]["event"], "configuration_error")
        if reason:
            self.assertIn(reason, logs[-1]["reason"])
        self.assertNotIn(SENTINEL, json.dumps(logs))
        return logs[-1]

    def test_invalid_configuration_is_refused_before_any_connection(self):
        dev = ["--allow-unsupported-platform"]
        self.refused(["worker", "--tenant", "not-a-uuid", *dev], reason="lowercase UUID")
        self.refused(["worker", "--tenant", TENANT.upper(), *dev], reason="lowercase UUID")
        self.refused(["worker", "--tenant", TENANT, "--lease-seconds", "0", *dev], reason="lease-seconds")
        self.refused(["worker", "--tenant", TENANT, "--poll-interval", "0.001", *dev], reason="poll-interval")
        self.refused(["worker", "--tenant", TENANT, "--max-db-failures", "0", *dev], reason="max-db-failures")
        self.refused(["worker", "--tenant", TENANT, "--backoff-cap", "600", *dev], reason="backoff-cap")
        self.refused(["worker", "--tenant", TENANT, "--adapter-entry", "../../bin/sh", *dev], reason="approved")
        self.refused(["worker", "--tenant", TENANT, "--worker-id", "Bad Id", *dev], reason="worker-id")
        self.refused(["relay", "--tenant", TENANT, "--consumer-file", "x.jsonl", "--batch", "1001"], reason="batch")
        self.refused(["worker", "--tenant", TENANT, *dev], environ={}, reason="CA_PG_SECRET_DIR")
        self.refused(["worker", "--tenant", TENANT, *dev],
                     environ={"CA_PG_SECRET_DIR": "/nonexistent-ca-dir", "CA_PLATFORM_DATABASE": "x"},
                     reason="password file")
        self.refused(["api", "--grants", "g.json"], environ={"CA_PG_SECRET_DIR": "x"}, reason="CA_API_DATABASE")

    @unittest.skipIf(os.name == "posix", "the adapter runtime is supported on POSIX")
    def test_the_worker_refuses_an_unsupported_platform_without_the_explicit_opt_in(self):
        self.refused(["worker", "--tenant", TENANT], reason="POSIX")

    def test_role_entry_points_are_separately_invocable(self):
        for role in ("api", "worker", "relay"):
            with self.subTest(role=role):
                proc = subprocess.run([sys.executable, "-I", str(REPO / "tools" / "platform_role.py"), role, "--help"],
                                      capture_output=True, timeout=60, env={"PATH": os.environ.get("PATH", ""),
                                                                            "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")})
                self.assertEqual(proc.returncode, 0, proc.stderr)
                self.assertIn(b"usage", proc.stdout)
        proc = subprocess.run([sys.executable, "-I", str(REPO / "tools" / "platform_role.py"), "worker",
                               "--tenant", TENANT, "--allow-unsupported-platform"], capture_output=True, timeout=60,
                              env={"PATH": os.environ.get("PATH", ""), "SYSTEMROOT": os.environ.get("SYSTEMROOT", "")})
        self.assertEqual(proc.returncode, roles.EXIT_CONFIG)
        record = json.loads(proc.stderr.decode().splitlines()[-1])
        self.assertEqual((record["event"], record["level"]), ("configuration_error", "error"))


class LoopTests(unittest.TestCase):
    def loop(self, step, connect, shutdown=None, **kwargs):
        waits = []
        shutdown = shutdown or roles.Shutdown()
        options = dict(poll_interval=0.5, max_db_failures=3, backoff_cap=2.0, observer=Observer(),
                       sleep=lambda s: waits.append(s))
        options.update(kwargs)
        code, done = roles.run_loop(step, connect, shutdown, **options)
        return code, done, waits

    def test_unreachable_database_exits_after_a_bounded_number_of_capped_retries(self):
        attempts = []

        def connect():
            attempts.append(1)
            raise FakeDbError("08000")
        code, done, waits = self.loop(lambda db: 1, connect, max_db_failures=4, backoff_cap=0.5)
        self.assertEqual((code, done, len(attempts)), (roles.EXIT_DB_UNAVAILABLE, 0, 4))
        self.assertEqual(len(waits), 3)
        self.assertTrue(all(0 < w <= 0.5 for w in waits))

    def test_a_non_transient_database_error_exits_at_once(self):
        def connect():
            raise FakeDbError("42501")  # insufficient privilege: retrying cannot help
        code, _, waits = self.loop(lambda db: 1, connect)
        self.assertEqual((code, waits), (roles.EXIT_DB_ERROR, []))

    def test_connection_loss_reconnects_and_resets_the_failure_count(self):
        results = iter([FakeDbError("08006"), 1, FakeDbError("57P01"), 1, 0])

        def step(db):
            value = next(results)
            if isinstance(value, Exception):
                raise value
            return value
        connects = []

        def connect():
            connects.append(1)
            return FakeDb()
        code, done, _ = self.loop(step, connect, max_db_failures=2, exit_when_idle=True)
        self.assertEqual((code, done, len(connects)), (roles.EXIT_OK, 2, 3))

    def test_other_exceptions_are_not_swallowed(self):
        def step(db):
            raise ValueError("bug")
        with self.assertRaises(ValueError):
            self.loop(step, FakeDb)

    def test_idle_polling_waits_the_poll_interval_and_stops_on_request(self):
        shutdown = roles.Shutdown()
        calls = []

        def step(db):
            calls.append(1)
            if len(calls) == 3:
                shutdown.request("test")
            return 0
        code, _, waits = self.loop(step, FakeDb, shutdown=shutdown, poll_interval=0.25)
        self.assertEqual((code, len(calls)), (roles.EXIT_OK, 3))
        self.assertEqual(waits, [0.25, 0.25, 0.25])

    def test_max_work_and_exit_when_idle(self):
        code, done, _ = self.loop(lambda db: 1, FakeDb, max_work=5)
        self.assertEqual((code, done), (roles.EXIT_OK, 5))
        code, done, waits = self.loop(lambda db: 0, FakeDb, exit_when_idle=True)
        self.assertEqual((code, done, waits), (roles.EXIT_OK, 0, []))


class ShutdownTests(unittest.TestCase):
    def test_no_new_claim_once_shutdown_has_begun(self):
        shutdown = roles.Shutdown()
        claimed = []

        def process_one(db, tenant, *args, **kwargs):
            claimed.append(tenant)
            shutdown.request("sigterm")  # arrives while the first job is being processed
            return {"outcome": "complete"}
        with mock.patch.object(roles.platform_worker, "process_one", process_one):
            step = roles.worker_step((TENANT, OTHER), "worker-1", None, None, {}, {}, 30, shutdown, Observer())
            self.assertEqual(step(FakeDb()), 1)
            code, done = roles.run_loop(step, FakeDb, shutdown, poll_interval=0.1, max_db_failures=1,
                                        backoff_cap=1, observer=Observer())
        self.assertEqual(claimed, [TENANT])  # the second tenant is never claimed for, and the loop never restarts
        self.assertEqual((code, done), (roles.EXIT_OK, 0))

    def test_a_second_signal_interrupts(self):
        shutdown = roles.Shutdown()
        shutdown._handler(signal.SIGINT, None)
        self.assertTrue(shutdown.requested)
        with self.assertRaises(KeyboardInterrupt):
            shutdown._handler(signal.SIGINT, None)

    def test_the_api_role_shutdown_hook_runs_outside_the_serving_thread(self):
        shutdown = roles.Shutdown()
        ran = []
        shutdown.on_request = lambda: ran.append(threading_ident())
        shutdown.request("sigterm")
        deadline = time.monotonic() + 5
        while not ran and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(ran)
        self.assertNotEqual(ran[0], threading_ident())


def threading_ident():
    import threading
    return threading.get_ident()


class ConsumerTests(unittest.TestCase):
    def event(self, n, tenant=TENANT):
        return SimpleNamespace(tenant_id=tenant, event_id=str(uuid.UUID(int=n)), job_id=str(uuid.UUID(int=1000 + n)),
                               event_type="acquisition.completed", payload={"n": n})

    def test_redelivery_is_recorded_and_applied_once(self):
        path = Path(tempfile.mkdtemp(prefix="ca-consumer-")) / "events.jsonl"
        self.addCleanup(lambda: (path.unlink(), path.parent.rmdir()))
        consumer = roles.FileConsumer(path)
        consumer.deliver(self.event(1))
        consumer.deliver(self.event(2))
        again = roles.FileConsumer(path)  # a restarted relay process reloads what was applied
        again.deliver(self.event(1))
        lines = roles.read_consumer(path)
        self.assertEqual([(line["event_id"][-1], line["duplicate"]) for line in lines],
                         [("1", False), ("2", False), ("1", True)])
        self.assertEqual((len(again.applied), again.duplicates), (2, 1))
        self.assertNotIn(TENANT, path.read_text(encoding="utf-8"))  # tenants appear as opaque references only


class AdapterIsolationTests(unittest.TestCase):
    def test_the_adapter_receives_no_database_credentials_or_descriptors(self):
        planted = {"CA_PG_SECRET_DIR": "/private/secrets", "CA_PLATFORM_DATABASE": "ca_platform",
                   "CA_PG_HOST": "127.0.0.1", "PGPASSWORD": SENTINEL, "CA_PG_PORT": "55432"}
        listener = socket.socket()  # stands in for the worker's open database connection
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        self.addCleanup(listener.close)
        listener.set_inheritable(True)  # even an inheritable descriptor is closed for the child
        with mock.patch.dict(os.environ, planted):
            outcome = RT.run_process(RT.APPROVED_ENTRY_POINTS["synthetic-probe"], b"{}", timeout_ms=10000,
                                     max_output_bytes=65536)
        self.assertEqual(outcome.status, "exited")
        probe = json.loads(outcome.stdout)
        self.assertEqual(probe["env"], sorted(RT.child_environment()))
        self.assertFalse(set(planted) & set(probe["env"]))
        self.assertNotIn(SENTINEL.encode(), outcome.stdout)
        if probe["fds"] is not None:  # Linux: only stdin, stdout, stderr and the listing's own descriptor
            self.assertLessEqual(set(probe["fds"]), {0, 1, 2, 3})
            self.assertNotIn(listener.fileno(), set(probe["fds"]) - {0, 1, 2, 3})


if __name__ == "__main__":
    unittest.main()
