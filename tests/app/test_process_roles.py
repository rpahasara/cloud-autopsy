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
        if reason:  # CA-AIR-003 OBS-02: the log carries the refusal's code, never its message
            self.assertEqual(logs[-1]["reason"], reason)
        self.assertNotIn(SENTINEL, json.dumps(logs))
        return logs[-1]

    def test_invalid_configuration_is_refused_before_any_connection(self):
        dev = ["--allow-unsupported-platform"]
        self.refused(["worker", "--tenant", "not-a-uuid", *dev], reason="tenant_invalid")
        self.refused(["worker", "--tenant", TENANT.upper(), *dev], reason="tenant_invalid")
        self.refused(["worker", "--tenant", TENANT, "--lease-seconds", "0", *dev], reason="lease_seconds_out_of_range")
        self.refused(["worker", "--tenant", TENANT, "--poll-interval", "0.001", *dev], reason="poll_interval_out_of_range")
        self.refused(["worker", "--tenant", TENANT, "--max-db-failures", "0", *dev], reason="max_db_failures_out_of_range")
        self.refused(["worker", "--tenant", TENANT, "--backoff-cap", "600", *dev], reason="backoff_cap_out_of_range")
        self.refused(["worker", "--tenant", TENANT, "--adapter-entry", "../../bin/sh", *dev], reason="adapter_entry_unapproved")
        self.refused(["worker", "--tenant", TENANT, "--worker-id", "Bad Id", *dev], reason="worker_id_invalid")
        self.refused(["relay", "--tenant", TENANT, "--consumer-file", "x.jsonl", "--batch", "1001"], reason="batch_out_of_range")
        self.refused(["worker", "--tenant", TENANT, *dev], environ={}, reason="secret_dir_missing")
        self.refused(["worker", "--tenant", TENANT, *dev],
                     environ={"CA_PG_SECRET_DIR": "/nonexistent-ca-dir", "CA_PLATFORM_DATABASE": "x"},
                     reason="password_unreadable")
        self.refused(["api", "--grants", "g.json"], environ={"CA_PG_SECRET_DIR": "x"}, reason="database_name_missing")

    @unittest.skipIf(os.name == "posix", "the adapter runtime is supported on POSIX")
    def test_the_worker_refuses_an_unsupported_platform_without_the_explicit_opt_in(self):
        self.refused(["worker", "--tenant", TENANT], reason="platform_unsupported")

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
    """The local test consumer (final integration gate, finding B): single writer, durable appends, recovery of
    an incomplete final record, fail-closed handling of a corrupt committed record."""

    def event(self, n, tenant=TENANT):
        return SimpleNamespace(tenant_id=tenant, event_id=str(uuid.UUID(int=n)), job_id=str(uuid.UUID(int=1000 + n)),
                               event_type="acquisition.completed", payload={"n": n})

    def path(self):
        directory = Path(tempfile.mkdtemp(prefix="ca-consumer-"))
        self.addCleanup(lambda: [f.unlink() for f in directory.iterdir()] and None or directory.rmdir())
        return directory / "events.jsonl"

    def consumer(self, path):
        c = roles.FileConsumer(path)
        self.addCleanup(c.close)
        return c

    def test_redelivery_is_recorded_and_applied_once(self):
        path = self.path()
        consumer = self.consumer(path)
        consumer.deliver(self.event(1))
        consumer.deliver(self.event(2))
        consumer.close()  # the relay process ends (single writer: a second consumer needs the first closed)
        again = self.consumer(path)  # a restarted relay process reloads what was applied
        again.deliver(self.event(1))
        lines = roles.read_consumer(path)
        self.assertEqual([(line["event_id"][-1], line["duplicate"]) for line in lines],
                         [("1", False), ("2", False), ("1", True)])
        self.assertEqual((len(again.applied), again.duplicates), (2, 1))
        self.assertNotIn(TENANT, path.read_text(encoding="utf-8"))  # tenants appear as opaque references only

    def test_a_second_simultaneous_consumer_of_the_same_file_is_refused(self):
        path = self.path()
        first = self.consumer(path)
        first.deliver(self.event(1))
        with self.assertRaises(roles.ConsumerError):
            roles.FileConsumer(path)
        script = ("import sys; sys.path.insert(0, sys.argv[1]); from cloud_autopsy.app import roles\n"
                  "try:\n    roles.FileConsumer(sys.argv[2])\nexcept roles.ConsumerError:\n    sys.exit(7)\n")
        other = subprocess.run([sys.executable, "-I", "-c", script, str(REPO / "src"), str(path)], timeout=60)
        self.assertEqual(other.returncode, 7)  # another process is refused too
        first.close()
        second = self.consumer(path)  # once the writer is gone, a new one may start
        self.assertEqual(second.applied, {self.event(1).event_id})

    def test_an_incomplete_final_record_is_quarantined_not_applied_and_redelivery_applies_it(self):
        path = self.path()
        first = self.consumer(path)
        first.deliver(self.event(1))
        first.deliver(self.event(2))
        first.close()
        committed = path.read_bytes()
        with open(path, "ab") as fh:  # termination during an append: part of a record, no line end
            fh.write(b'{"duplicate":false,"event_id":"' + self.event(3).event_id.encode()[:20])
        again = self.consumer(path)
        self.assertEqual(path.read_bytes(), committed)  # every committed record is kept, byte for byte
        quarantined = sorted(path.parent.glob("events.jsonl.incomplete*"))
        self.assertEqual(len(quarantined), 1)
        self.assertTrue(quarantined[0].read_bytes().startswith(b'{"duplicate":false'))
        self.assertEqual(again.applied, {self.event(1).event_id, self.event(2).event_id})
        self.assertEqual(again.recovered_incomplete, 1)
        again.deliver(self.event(3))  # the relay never acknowledged event 3, so it is delivered again
        self.assertEqual([(r["event_id"], r["duplicate"]) for r in roles.read_consumer(path)][-1],
                         (self.event(3).event_id, False))

    def test_a_complete_but_unterminated_final_record_is_not_trusted(self):
        path = self.path()
        first = self.consumer(path)
        first.deliver(self.event(1))
        first.close()
        record = path.read_bytes()
        with open(path, "ab") as fh:  # the whole record but not its line end: the fsync was never confirmed
            fh.write(record.replace(self.event(1).event_id.encode(), self.event(2).event_id.encode()).rstrip(b"\n"))
        again = self.consumer(path)
        self.assertEqual(again.applied, {self.event(1).event_id})
        self.assertEqual(path.read_bytes(), record)

    def test_a_corrupt_committed_record_fails_closed_and_nothing_is_discarded(self):
        path = self.path()
        first = self.consumer(path)
        first.deliver(self.event(1))
        first.deliver(self.event(2))
        first.close()
        data = path.read_bytes()
        broken = data.replace(b'"duplicate":false', b'"duplicate":fals', 1)
        path.write_bytes(broken)
        with self.assertRaises(roles.ConsumerError):
            roles.FileConsumer(path)
        self.assertEqual(path.read_bytes(), broken)  # nothing rewritten, truncated or quarantined
        self.assertEqual(list(path.parent.glob("events.jsonl.incomplete*")), [])

    def test_a_failed_durable_write_is_never_acknowledged_and_leaves_no_partial_record(self):
        path = self.path()
        consumer = self.consumer(path)
        consumer.deliver(self.event(1))
        before = path.read_bytes()
        with mock.patch.object(roles.os, "fsync", side_effect=OSError("disk failure")):
            with self.assertRaises(roles.ConsumerError):
                consumer.deliver(self.event(2))  # raising makes the relay roll back: no acknowledgement
        self.assertEqual(path.read_bytes(), before)
        self.assertNotIn(self.event(2).event_id, consumer.applied)
        with self.assertRaises(roles.ConsumerError):
            consumer.deliver(self.event(3))  # after an uncertain write the consumer accepts nothing more
        consumer.close()
        self.assertEqual(self.consumer(path).applied, {self.event(1).event_id})


class FakeConnection:
    def __init__(self, row):
        self.row, self.closed = row, False

    def one(self, sql, **params):
        return self.row

    def close(self):
        self.closed = True


class FakeAdapter:
    """Stands in for ``db.adapter``: each new connection reports the next identity row
    (current_user, rolsuper, rolbypassrls, default_transaction_read_only)."""

    class DbError(Exception):
        def __init__(self, sqlstate, message):
            super().__init__(f"{sqlstate}: {message}")
            self.sqlstate = sqlstate

    @staticmethod
    def Endpoint(*parts):  # noqa: N802 - mirrors the adapter's class name
        return parts

    def __init__(self, rows):
        self.rows, self.made = list(rows), []

    def Database(self, endpoint, user, password, **kwargs):  # noqa: N802
        connection = FakeConnection(self.rows.pop(0))
        self.made.append(connection)
        return connection


class FakeApiServer:
    port = 0

    def serve_forever(self, poll_interval=0.5):
        pass

    def shutdown(self):
        pass

    def server_close(self):
        pass


GOOD_ENGINE = ("ca_engine", False, False, "on")
BAD_IDENTITIES = {"superuser": ("ca_engine", True, False, "on"), "bypassrls": ("ca_engine", False, True, "on"),
                  "other role": ("ca_platform_admin", False, False, "on"), "not read-only": ("ca_engine", False, False, "off")}


class DatabaseIdentityTests(unittest.TestCase):
    """Final integration gate, finding A: every role, the API included, verifies its database identity."""

    def setUp(self):
        self.addCleanup(signal.signal, signal.SIGINT, signal.getsignal(signal.SIGINT))
        if hasattr(signal, "SIGTERM"):
            self.addCleanup(signal.signal, signal.SIGTERM, signal.getsignal(signal.SIGTERM))
        self.environ = {"CA_PG_SECRET_DIR": str(secret_dir(self)), "CA_API_DATABASE": "ca_test",
                        "CA_PLATFORM_DATABASE": "ca_test"}

    def run_api(self, rows):
        import types
        adapter, built = FakeAdapter(rows), []
        fake = types.ModuleType("cloud_autopsy.api.server")
        fake.build = lambda grants, connect, port, observer=None: built.append(connect) or FakeApiServer()
        self.enterContext(mock.patch.object(roles, "_adapter", lambda: adapter))  # also for later connections
        with mock.patch.dict(sys.modules, {"cloud_autopsy.api.server": fake}):
            code, logs = run_main(["api", "--grants", "grants.json"], self.environ)
        return code, logs, adapter, built

    def test_the_api_role_refuses_unexpected_identities_before_serving(self):
        for name, row in BAD_IDENTITIES.items():
            with self.subTest(identity=name):
                code, logs, adapter, built = self.run_api([row])
                self.assertEqual(code, roles.EXIT_CONFIG, logs)
                self.assertEqual(built, [])  # no server was built, so no request was ever served
                self.assertEqual([c.closed for c in adapter.made], [True])  # the rejected connection is closed
                self.assertFalse([r for r in logs if r["event"] == "role_started"])

    def test_the_api_role_checks_every_later_connection(self):
        for name, row in BAD_IDENTITIES.items():
            with self.subTest(identity=name):
                code, logs, adapter, built = self.run_api([GOOD_ENGINE, row])
                self.assertEqual(code, roles.EXIT_OK, logs)
                self.assertEqual(len(built), 1)
                with self.assertRaises(FakeAdapter.DbError) as caught:
                    built[0]()  # a request's connection: refused as a database error (served as unavailable)
                self.assertEqual(caught.exception.sqlstate, "28000")
                self.assertEqual([c.closed for c in adapter.made], [True, True])

    def test_the_api_role_serves_with_the_expected_identity(self):
        code, logs, adapter, built = self.run_api([GOOD_ENGINE, GOOD_ENGINE])
        self.assertEqual(code, roles.EXIT_OK)
        connection = built[0]()
        self.assertFalse(connection.closed)
        started = [r for r in logs if r["event"] == "role_started"]
        self.assertEqual(started[0]["host"], "127.0.0.1")

    def test_worker_and_relay_connections_refuse_privileged_identities(self):
        for role, user in (("worker", "ca_worker"), ("relay", "ca_relay")):
            for name, row in {"superuser": (user, True, False, "off"), "bypassrls": (user, False, True, "off"),
                              "other role": ("ca_engine", False, False, "off")}.items():
                with self.subTest(role=role, identity=name):
                    adapter = FakeAdapter([row])
                    with mock.patch.object(roles, "_adapter", lambda: adapter):
                        with self.assertRaises(roles.ConfigError):
                            roles.connector(role, self.environ)()
                    self.assertEqual([c.closed for c in adapter.made], [True])
            adapter = FakeAdapter([(user, False, False, "off")])  # read-write is expected for these roles
            with mock.patch.object(roles, "_adapter", lambda: adapter):
                self.assertIs(roles.connector(role, self.environ)(), adapter.made[0])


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
