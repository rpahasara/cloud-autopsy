"""Separately runnable platform process roles (CA-MS-03, FND-007): ``api``, ``worker`` and ``relay``.

  python -I -m cloud_autopsy.app.roles api    --grants FILE [--port N]
  python -I -m cloud_autopsy.app.roles worker --tenant UUID [--tenant UUID ...] [options]
  python -I -m cloud_autopsy.app.roles relay  --tenant UUID [--tenant UUID ...] --consumer-file FILE [options]

Each role is its own OS process with one responsibility and one least-privilege database role:

| Role | Responsibility | Database role | Database (environment) |
|---|---|---|---|
| ``api`` | the existing read-only investigation API on 127.0.0.1 | ``ca_engine`` (read-only, sealed views) | ``CA_API_DATABASE`` |
| ``worker`` | claims ``adapter.acquire`` jobs, runs the approved synthetic adapter, acknowledges | ``ca_worker`` | ``CA_PLATFORM_DATABASE`` |
| ``relay`` | hands unpublished outbox events to the local file consumer and marks them published | ``ca_relay`` | ``CA_PLATFORM_DATABASE`` |

Common configuration: ``CA_PG_HOST`` (default 127.0.0.1), ``CA_PG_PORT`` (default 55432) and
``CA_PG_SECRET_DIR``, the private directory holding ``<role>.password``. Passwords are read from that file only,
never from arguments, and never logged. A role refuses to run as a superuser or a role that bypasses row-level
security. The worker and relay act only for the tenants named with ``--tenant``.

Shutdown. SIGTERM or SIGINT starts a controlled shutdown: the worker and relay finish the step in progress
(for the worker, at most one job, which is bounded by the adapter runtime), claim nothing new, close their
connection and exit 0; the API stops accepting connections. A second signal interrupts at once: the adapter
runtime kills its child, and the unfinished job keeps its lease until it expires and is reclaimed (delivery is
at-least-once). Nothing unfinished is lost: an uncommitted acknowledgement rolls back with its connection.

Polling and database failures are bounded. An idle worker or relay waits ``--poll-interval`` seconds between
passes. A transient database failure (connection loss, server shutdown, too many connections) closes the
connection and retries after an exponential backoff capped at ``--backoff-cap`` seconds; after
``--max-db-failures`` consecutive failures the process exits 3. Any other database error exits 4. A
configuration error exits 2, and a second interrupt exits 130.

The adapter subprocess never receives database credentials: the runtime builds its whole environment
(``worker.runtime.child_environment``) and closes every inherited file descriptor, including the database
socket. Process separation is not a sandbox (ING-003, CA-MS-04). Synthetic data only; no external delivery.
"""

import argparse
import json
import os
import signal
import sys
import threading
import time
from pathlib import Path

from ..core import identity as I
from ..core import protocol as P
from ..core import registry as R
from ..core.observability import Observer, tenant_ref
from ..db import queue
from ..worker import runtime as RT
from . import platform_worker

LOOPBACK = "127.0.0.1"
EXIT_OK, EXIT_CONFIG, EXIT_DB_UNAVAILABLE, EXIT_DB_ERROR, EXIT_INTERRUPTED = 0, 2, 3, 4, 130
TRANSIENT_SQLSTATE_PREFIXES = ("08", "57P", "53300", "40001", "40P01", "55P03")
VECTORS = Path(__file__).resolve().parent.parent / "core" / "vectors"
SYNTHETIC_REGISTRY = VECTORS / "ca-resource-registry-0.1-synthetic.json"
SYNTHETIC_MANIFEST = VECTORS / "synthetic-k8s-adapter-manifest.json"
ROLE_DATABASE = {"worker": ("ca_worker", "CA_PLATFORM_DATABASE"), "relay": ("ca_relay", "CA_PLATFORM_DATABASE"),
                 "api": ("ca_engine", "CA_API_DATABASE")}
BOUNDS = {"poll_interval": (0.05, 60.0), "backoff_cap": (0.1, 60.0), "max_db_failures": (1, 20),
          "lease_seconds": (1, queue.MAX_LEASE_SECONDS), "batch": (1, queue.MAX_RELAY_BATCH),
          "max_jobs": (1, 100_000)}


class ConfigError(ValueError):
    """The process was started with an invalid or incomplete configuration (exit 2)."""


def _adapter():
    """The database adapter, imported only when a role connects (the driver is not needed to validate config)."""
    from ..db import adapter
    return adapter


def is_db_error(exc):
    return isinstance(getattr(exc, "sqlstate", None), str)


def transient(exc):
    return is_db_error(exc) and exc.sqlstate.startswith(TRANSIENT_SQLSTATE_PREFIXES)


def _bounded(name, value):
    low, high = BOUNDS[name]
    if value is None or isinstance(value, bool) or not low <= value <= high:
        raise ConfigError(f"--{name.replace('_', '-')} must be within {low}..{high}")
    return value


def _tenants(values):
    tenants = []
    for value in values or ():
        try:
            I.validate_tenant(value)
        except I.IdentityError:
            raise ConfigError("--tenant must be a lowercase UUID") from None
        if value not in tenants:
            tenants.append(value)
    if not tenants:
        raise ConfigError("at least one --tenant is required")
    return tuple(tenants)


def database_settings(role, environ):
    """((host, port, database), user, password) for ``role`` from the environment and the secret directory."""
    user, db_var = ROLE_DATABASE[role]
    secret_dir, database = environ.get("CA_PG_SECRET_DIR"), environ.get(db_var)
    if not secret_dir or not database:
        raise ConfigError(f"CA_PG_SECRET_DIR and {db_var} must be set")
    try:
        port = int(environ.get("CA_PG_PORT", "55432"))
    except ValueError:
        raise ConfigError("CA_PG_PORT must be an integer") from None
    try:
        password = (Path(secret_dir) / f"{user}.password").read_text(encoding="ascii").strip()
    except (OSError, UnicodeDecodeError):
        raise ConfigError(f"cannot read the {user} password file in CA_PG_SECRET_DIR") from None
    if not password:
        raise ConfigError(f"the {user} password file is empty")
    return (environ.get("CA_PG_HOST", LOOPBACK), port, database), user, password


def connector(role, environ, timeout=10):
    """A ``connect()`` for ``role`` that also refuses privileged database roles."""
    endpoint, user, password = database_settings(role, environ)

    def connect():
        a = _adapter()
        db = a.Database(a.Endpoint(*endpoint), user, password, timeout=timeout,
                        application_name=f"cloud-autopsy-{role}")
        try:
            row = db.one("SELECT current_user::text, rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        except Exception:
            db.close()
            raise
        if row is None or row[0] != user or row[1] or row[2]:
            db.close()
            raise ConfigError(f"the {role} role must connect as the unprivileged {user} role")
        return db
    return connect


class Shutdown:
    """Signal handling: the first SIGTERM/SIGINT requests a controlled stop, a second one interrupts."""

    def __init__(self, observer=None):
        self.event = threading.Event()
        self.observer = observer
        self.on_request = None  # optional callable run (in a new thread) when a stop is first requested

    def request(self, reason="requested"):
        if self.event.is_set():
            return False
        self.event.set()
        if self.observer is not None:
            self.observer.log("info", "shutdown_requested", reason=reason)
        if self.on_request is not None:
            threading.Thread(target=self.on_request, daemon=True).start()
        return True

    def _handler(self, signum, frame):  # noqa: ARG002
        if not self.request(signal.Signals(signum).name.lower()):
            raise KeyboardInterrupt  # second signal: interrupt the step in progress

    def install(self):
        for name in ("SIGTERM", "SIGINT"):
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), self._handler)
        return self

    @property
    def requested(self):
        return self.event.is_set()

    def wait(self, seconds):
        """Sleep up to ``seconds``, returning early when a stop is requested."""
        return self.event.wait(seconds)


def run_loop(step, connect, shutdown, *, poll_interval, max_db_failures, backoff_cap, observer, exit_when_idle=False,
             max_work=None, sleep=None):
    """Repeat ``step(db) -> units of work done`` until a stop is requested; returns ``(exit code, work done)``.

    Never claims new work once a stop is requested (``step`` must check ``shutdown.requested`` between units).
    Waits are bounded; transient database failures are retried with a capped backoff, at most
    ``max_db_failures`` times in a row.
    """
    wait = sleep or shutdown.wait
    db, failures, done = None, 0, 0
    try:
        while not shutdown.requested:
            if db is None:
                try:
                    db = connect()
                except Exception as exc:  # noqa: BLE001 - only database errors are handled here
                    if not is_db_error(exc):
                        raise
                    if not transient(exc):
                        observer.log("error", "database_error", sqlstate=exc.sqlstate)
                        return EXIT_DB_ERROR, done
                    failures += 1
                    observer.log("warning", "database_unavailable", sqlstate=exc.sqlstate, failures=failures)
                    if failures >= max_db_failures:
                        return EXIT_DB_UNAVAILABLE, done
                    wait(min(backoff_cap, 0.1 * 2 ** failures))
                    continue
            try:
                worked = step(db)
            except Exception as exc:  # noqa: BLE001 - only database errors are handled here
                if not is_db_error(exc):
                    raise
                db.close()
                db = None
                if not transient(exc):
                    observer.log("error", "database_error", sqlstate=exc.sqlstate)
                    return EXIT_DB_ERROR, done
                failures += 1
                observer.log("warning", "database_unavailable", sqlstate=exc.sqlstate, failures=failures)
                if failures >= max_db_failures:
                    return EXIT_DB_UNAVAILABLE, done
                wait(min(backoff_cap, 0.1 * 2 ** failures))
                continue
            failures = 0
            done += worked
            if max_work is not None and done >= max_work:
                break
            if not worked:
                if exit_when_idle:
                    break
                wait(poll_interval)
        return EXIT_OK, done
    finally:
        if db is not None:
            db.close()


# ----------------------------------------------------------------------------------------------- worker

def approved_adapters():
    """The approved synthetic registry and manifest (CA-MS-03 has no real provider adapter)."""
    registry = R.load(SYNTHETIC_REGISTRY.read_bytes())
    manifest = P.decode_manifest(json.loads(SYNTHETIC_MANIFEST.read_bytes().decode("utf-8")), registry)
    return registry, {manifest.digest: manifest}, manifest.adapter_id


def worker_step(tenants, worker_id, runtime, registry, manifests, entry_points, lease_seconds, shutdown, observer,
                summaries=None):
    def step(db):
        processed = 0
        for tenant in tenants:
            if shutdown.requested:
                break  # no new claim once shutdown has begun
            summary = platform_worker.process_one(db, tenant, worker_id, runtime, registry, manifests, entry_points,
                                                  lease_seconds=lease_seconds, observer=observer)
            if summary is not None:
                processed += 1
                if summaries is not None:
                    summaries.append(summary)
        return processed
    return step


def run_worker(args, environ, observer, shutdown):
    tenants = _tenants(args.tenant)
    lease = _bounded("lease_seconds", args.lease_seconds)
    if args.adapter_entry not in RT.APPROVED_ENTRY_POINTS:
        raise ConfigError("--adapter-entry must name an approved entry point")
    if not queue.WORKER_ID.fullmatch(args.worker_id):
        raise ConfigError("--worker-id is malformed")
    try:
        runtime = RT.AdapterRuntime(allow_unsupported_platform=args.allow_unsupported_platform)
    except RT.RuntimeConfigError as exc:
        raise ConfigError(str(exc)) from None
    registry, manifests, adapter_id = approved_adapters()
    step = worker_step(tenants, args.worker_id, runtime, registry, manifests, {adapter_id: args.adapter_entry},
                       lease, shutdown, observer)
    return _run_polling("worker", args, environ, observer, shutdown, step,
                        dict(worker_id=args.worker_id, tenants=[tenant_ref(t) for t in tenants], lease_seconds=lease,
                             adapter_entry=args.adapter_entry,
                             unsupported_platform=os.name not in RT.SUPPORTED_PLATFORMS))


# ------------------------------------------------------------------------------------------------ relay

class FileConsumer:
    """Controlled local test consumer: appends each delivery as one JSON line and applies events idempotently.

    Delivery is at-least-once, so the consumer de-duplicates by ``event_id``: a redelivered event is recorded
    with ``"duplicate": true`` and not applied again. Each line is flushed and fsynced before ``deliver``
    returns, so a delivery is durable before the relay can acknowledge it. Tenants appear only as opaque
    references. No external system is contacted.
    """

    def __init__(self, path):
        self.path = Path(path)
        self.applied = set()
        self.duplicates = 0
        if self.path.exists():
            for line in self.path.read_text(encoding="utf-8").splitlines():
                record = json.loads(line)
                if not record["duplicate"]:
                    self.applied.add(record["event_id"])

    def deliver(self, event):
        duplicate = event.event_id in self.applied
        record = {"event_id": event.event_id, "job_id": event.job_id, "event_type": event.event_type,
                  "tenant_ref": tenant_ref(event.tenant_id), "payload": event.payload, "duplicate": duplicate}
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        if duplicate:
            self.duplicates += 1
        else:
            self.applied.add(event.event_id)


def read_consumer(path):
    """Every delivery line of a ``FileConsumer`` file, in order."""
    p = Path(path)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]


def relay_step(tenants, consumer, batch, shutdown, observer):
    def step(db):
        published = 0
        for tenant in tenants:
            if shutdown.requested:
                break
            count = queue.relay(db, tenant, consumer.deliver, limit=batch)
            if count:
                observer.metrics.inc("outbox_events_relayed_total", {"tenant": tenant_ref(tenant)}, count)
            published += count
        return published
    return step


def run_relay(args, environ, observer, shutdown):
    tenants = _tenants(args.tenant)
    batch = _bounded("batch", args.batch)
    if not args.consumer_file:
        raise ConfigError("--consumer-file is required (the local test consumer; no external delivery)")
    try:
        consumer = FileConsumer(args.consumer_file)
    except (OSError, ValueError, KeyError):
        raise ConfigError("--consumer-file is not a readable consumer file") from None
    step = relay_step(tenants, consumer, batch, shutdown, observer)
    code = _run_polling("relay", args, environ, observer, shutdown, step,
                        dict(tenants=[tenant_ref(t) for t in tenants], batch=batch))
    observer.log("info", "consumer_summary", applied=len(consumer.applied), duplicates=consumer.duplicates)
    return code


def _run_polling(role, args, environ, observer, shutdown, step, started):
    poll = _bounded("poll_interval", args.poll_interval)
    cap = _bounded("backoff_cap", args.backoff_cap)
    failures = _bounded("max_db_failures", args.max_db_failures)
    max_work = None if args.max_work is None else _bounded("max_jobs", args.max_work)
    connect = connector(role, environ)
    observer.log("info", "role_started", role=role, pid=os.getpid(), poll_interval=poll, **started)
    start = time.monotonic()
    code, done = run_loop(step, connect, shutdown, poll_interval=poll, max_db_failures=failures, backoff_cap=cap,
                          observer=observer, exit_when_idle=args.exit_when_idle, max_work=max_work)
    observer.log("info" if code == EXIT_OK else "error", "role_stopped", role=role, exit_code=code, work_done=done,
                 shutdown_requested=shutdown.requested, duration_ms=int((time.monotonic() - start) * 1000))
    return code


# -------------------------------------------------------------------------------------------------- api

def run_api(args, environ, observer, shutdown):
    if not args.grants:
        raise ConfigError("--grants is required")
    endpoint, user, password = database_settings("api", environ)
    from ..api import server as api_server  # imports the database driver: only after the configuration is valid
    from ..api.transport import LOOPBACK as API_LOOPBACK

    def connect():
        a = _adapter()
        return a.Database(a.Endpoint(*endpoint), user, password, application_name="cloud-autopsy-api")
    server = api_server.build(args.grants, connect, args.port, observer=observer)
    shutdown.on_request = server.shutdown  # serve_forever runs in this thread; shutdown() must run in another
    observer.log("info", "role_started", role="api", pid=os.getpid(), host=API_LOOPBACK, port=server.port)
    try:
        server.serve_forever(poll_interval=0.25)
    finally:
        server.server_close()
    observer.log("info", "role_stopped", role="api", exit_code=EXIT_OK, shutdown_requested=shutdown.requested)
    return EXIT_OK


# ------------------------------------------------------------------------------------------------- main

def parser():
    p = argparse.ArgumentParser(prog="python -I -m cloud_autopsy.app.roles",
                                description="CA-MS-03 platform process roles (synthetic data only)")
    sub = p.add_subparsers(dest="role", required=True)
    api = sub.add_parser("api", help="the read-only investigation API on 127.0.0.1")
    api.add_argument("--grants", required=True, help="grants file outside any Git working tree")
    api.add_argument("--port", type=int, default=8765)
    for name in ("worker", "relay"):
        r = sub.add_parser(name)
        r.add_argument("--tenant", action="append", required=True, help="tenant UUID this process serves")
        r.add_argument("--poll-interval", type=float, default=1.0)
        r.add_argument("--max-db-failures", type=int, default=5)
        r.add_argument("--backoff-cap", type=float, default=30.0)
        r.add_argument("--exit-when-idle", action="store_true", help="exit 0 after a pass that found no work")
        r.add_argument("--max-work", type=int, default=None, help="exit 0 after this many jobs or events")
    worker = sub.choices["worker"]
    worker.add_argument("--worker-id", default=f"worker-{os.getpid()}")
    worker.add_argument("--lease-seconds", type=int, default=60)
    worker.add_argument("--adapter-entry", default="synthetic-k8s", help="approved synthetic entry point")
    worker.add_argument("--allow-unsupported-platform", action="store_true",
                        help="UNSUPPORTED, development and test only: run the adapter runtime off POSIX")
    relay = sub.choices["relay"]
    relay.add_argument("--consumer-file", required=True, help="local test consumer file (JSON lines)")
    relay.add_argument("--batch", type=int, default=100)
    return p


def main(argv=None, environ=None, sink=None):
    args = parser().parse_args(argv)
    environ = os.environ if environ is None else environ
    observer = Observer(sink=sink or (lambda line: (sys.stderr.write(line + "\n"), sys.stderr.flush())))
    shutdown = Shutdown(observer).install()
    run = {"api": run_api, "worker": run_worker, "relay": run_relay}[args.role]
    try:
        return run(args, environ, observer, shutdown)
    except ConfigError as exc:
        observer.log("error", "configuration_error", role=args.role, reason=str(exc))
        return EXIT_CONFIG
    except KeyboardInterrupt:
        observer.log("warning", "interrupted", role=args.role)
        return EXIT_INTERRUPTED


if __name__ == "__main__":
    sys.exit(main())
