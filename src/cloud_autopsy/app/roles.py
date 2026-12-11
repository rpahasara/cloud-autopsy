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
never from arguments, and never logged. The worker and relay act only for the tenants named with ``--tenant``.

Database identity. Every connection of every role, the API included, is checked before it is used: it must
be the role's own database user, not a superuser, not a role that bypasses row-level security, and for the
API read-only by default (``default_transaction_read_only``). A rejected connection is closed at once. At
startup a rejected identity is a configuration error (exit 2) and the API refuses to serve; the API checks
its first connection before it binds its port. A later API connection that fails the check is refused like
an unavailable database (the request is answered 503); the worker and relay stop with exit 2.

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
from ..worker import isolation as ISO
from . import platform_worker

LOOPBACK = "127.0.0.1"
DEVELOPMENT, SECURE = "development", "secure"  # CA-MS-04: CA_SECURITY_MODE (development is the historical default)
EXIT_OK, EXIT_CONFIG, EXIT_DB_UNAVAILABLE, EXIT_DB_ERROR, EXIT_CONSUMER, EXIT_INTERRUPTED = 0, 2, 3, 4, 5, 130
IDENTITY_SQL = ("SELECT current_user::text, rolsuper, rolbypassrls, current_setting('default_transaction_read_only') "
                "FROM pg_roles WHERE rolname = current_user")
READ_ONLY_ROLES = frozenset({"api"})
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
    """The process was started with an invalid or incomplete configuration (exit 2).

    The message is for the operator's terminal and tests; only ``code``, a member of the closed vocabulary
    ``observability.CONFIGURATION_REASONS``, is logged (CA-AIR-003 OBS-02)."""

    def __init__(self, message, code="configuration_invalid"):
        super().__init__(message)
        self.code = code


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
        raise ConfigError(f"--{name.replace('_', '-')} must be within {low}..{high}", code=f"{name}_out_of_range")
    return value


def _tenants(values):
    tenants = []
    for value in values or ():
        try:
            I.validate_tenant(value)
        except I.IdentityError:
            raise ConfigError("--tenant must be a lowercase UUID", code="tenant_invalid") from None
        if value not in tenants:
            tenants.append(value)
    if not tenants:
        raise ConfigError("at least one --tenant is required", code="tenant_missing")
    return tuple(tenants)


def security_mode(environ):
    """``development`` (historical default) or ``secure`` (CA-MS-04), from ``CA_SECURITY_MODE``."""
    mode = environ.get("CA_SECURITY_MODE", DEVELOPMENT)
    if mode not in (DEVELOPMENT, SECURE):
        raise ConfigError(f"CA_SECURITY_MODE must be {DEVELOPMENT!r} or {SECURE!r}", code="security_mode_invalid")
    return mode


def _secure_password(secret_dir, user, environ):
    """Secure mode (CA-MS-04 P1/P5): the role's own credential directory, checked on the opened objects.

    Refused (AT-06) if the process can see any migration credential: a migration credential directory in its
    environment, or a migrator password, or any other role's password file in its directory."""
    from ..db import credentials
    if environ.get("CA_PG_MIGRATION_SECRET_DIR"):
        raise ConfigError("secure mode refuses a process role that is given the migration credential directory", code="migration_credential_present")
    try:
        names = os.listdir(secret_dir)
    except OSError:
        raise ConfigError("cannot list CA_PG_SECRET_DIR", code="secret_dir_unreadable") from None
    foreign = sorted(n for n in names if n != f"{user}.password")
    if any(n.startswith("ca_migrator") for n in foreign):
        raise ConfigError("secure mode refuses to start: the migrator credential is readable by this process role", code="migration_credential_readable")
    if foreign:
        raise ConfigError("secure mode requires a credential directory holding only this role's credential", code="credential_dir_not_exclusive")
    if os.geteuid() == 0:
        raise ConfigError("secure mode refuses to run a process role as root", code="root_refused")
    if _foreign_credential_readable(secret_dir, user):
        # CA4-GPT-006: per-role directories under one OS user are directory separation only.
        raise ConfigError("secure mode refuses to start: credentials are not separated by OS identity "
                          "(another role's credential is readable by this process)", code="credentials_not_separated")
    try:
        return credentials.read_secret(secret_dir, f"{user}.password")
    except credentials.CredentialError as exc:
        raise ConfigError(f"the {user} credential file is refused ({exc.check})", code="credential_file_refused") from None


def _foreign_credential_readable(secret_dir, user):
    """True if this process can open another login role's credential in the documented layout next to its own
    directory: ``<parent>/<role>.password`` or ``<parent>/<role>/<role>.password``. With one OS user per process
    role (a root-owned 0711 credential root, each role's directory owned by that role's user) none is openable.
    Credentials stored outside that layout are not discoverable here; the deployment must keep them out of the
    process's reach."""
    from ..db import bootstrap
    parent = os.path.dirname(os.path.realpath(secret_dir))
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    for role, (login, _) in bootstrap.ROLES.items():
        if not login or role == user:
            continue
        for candidate in (os.path.join(parent, f"{role}.password"), os.path.join(parent, role, f"{role}.password")):
            try:
                os.close(os.open(candidate, flags))
                return True
            except OSError:
                continue
    return False


def tls_settings(environ):
    """Secure mode: (ssl_context, minimum) from ``CA_PG_SSL_ROOT_CERT`` and ``CA_PG_SSL_MIN_PROTOCOL``."""
    from ..db import tls
    minimum = environ.get("CA_PG_SSL_MIN_PROTOCOL", tls.DEFAULT_MINIMUM)
    try:
        return tls.verified_context(environ.get("CA_PG_SSL_ROOT_CERT"), minimum), minimum
    except tls.TlsConfigError as exc:
        raise ConfigError(f"secure mode TLS configuration: {exc}", code="tls_configuration_invalid") from None


LOCAL_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})


def _local_host(host):
    """True for a loopback address, ``localhost`` or a Unix-socket directory (an absolute path)."""
    return host in LOCAL_HOSTS or host.startswith("/")


def database_settings(role, environ):
    """((host, port, database), user, password) for ``role`` from the environment and the secret directory."""
    user, db_var = ROLE_DATABASE[role]
    secret_dir, database = environ.get("CA_PG_SECRET_DIR"), environ.get(db_var)
    if not secret_dir or not database:
        raise ConfigError(f"CA_PG_SECRET_DIR and {db_var} must be set",
                          code="secret_dir_missing" if not secret_dir else "database_name_missing")
    try:
        port = int(environ.get("CA_PG_PORT", "55432"))
    except ValueError:
        raise ConfigError("CA_PG_PORT must be an integer", code="port_invalid") from None
    host = environ.get("CA_PG_HOST", LOOPBACK)
    mode = security_mode(environ)
    if mode == DEVELOPMENT and not _local_host(host):
        # CA-AIR-003 TLS-02: development mode (no TLS, shared credential directory) is never selected, by default
        # or explicitly, for a database that is not on this machine. A remote database needs secure mode.
        raise ConfigError("development mode is limited to a loopback or local-socket database; "
                          "set CA_SECURITY_MODE=secure for any other host", code="development_mode_remote_refused")
    if mode == SECURE:
        password = _secure_password(secret_dir, user, environ)
    else:
        try:
            password = (Path(secret_dir) / f"{user}.password").read_text(encoding="ascii").strip()
        except (OSError, UnicodeDecodeError):
            raise ConfigError(f"cannot read the {user} password file in CA_PG_SECRET_DIR", code="password_unreadable") from None
    if not password:
        raise ConfigError(f"the {user} password file is empty", code="password_empty")
    return (host, port, database), user, password


def identity_problem(row, role, user):
    """Why a connection whose ``IDENTITY_SQL`` row is ``row`` may not serve ``role``, or None."""
    if row is None or row[0] != user:
        return f"the {role} role must connect as {user}"
    if row[1]:
        return f"the {role} role refuses a superuser connection"
    if row[2]:
        return f"the {role} role refuses a connection that bypasses row-level security"
    if role in READ_ONLY_ROLES and row[3] != "on":
        return f"the {role} role requires {user} to be read-only by default"
    return None


_IDENTITY_CODES = (("must connect as", "database_identity_wrong_user"),
                   ("superuser", "database_identity_superuser"),
                   ("bypasses row-level security", "database_identity_bypasses_rls"),
                   ("read-only", "database_identity_not_read_only"),
                   ("refuses the connection", "database_tls_refused"))


def _identity_code(problem):
    """The fixed code for one of ``identity_problem``'s (or the TLS check's) refusals; the message is not logged."""
    return next((code for marker, code in _IDENTITY_CODES if marker in problem), "database_identity_refused")


def connector(role, environ, timeout=10, refuse=None):
    """A ``connect()`` for ``role`` that verifies the database identity of every connection it opens.

    A rejected connection is closed and ``refuse(reason)`` is raised (default: ``ConfigError``)."""
    endpoint, user, password = database_settings(role, environ)
    refuse = refuse or (lambda problem: ConfigError(problem, code=_identity_code(problem)))
    context, minimum = tls_settings(environ) if security_mode(environ) == SECURE else (None, None)

    def connect():
        a = _adapter()
        db = a.Database(a.Endpoint(*endpoint), user, password, timeout=timeout,
                        application_name=f"cloud-autopsy-{role}", ssl_context=context)
        try:
            problem = identity_problem(db.one(IDENTITY_SQL), role, user)
            if problem is None and context is not None:
                from ..db import tls
                try:
                    tls.require_tls(db, minimum)  # the server's own view of this connection
                except tls.TlsVerificationError as exc:
                    problem = f"the {role} role refuses the connection: {exc}"
        except BaseException:
            db.close()
            raise
        if problem:
            db.close()
            raise refuse(problem)
        return db
    return connect


def _refused_as_unavailable(reason):
    """For the API's per-request connections: an identity refusal is served like an unavailable database."""
    return _adapter().DbError("28000", reason)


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
        raise ConfigError("--adapter-entry must name an approved entry point", code="adapter_entry_unapproved")
    if not queue.WORKER_ID.fullmatch(args.worker_id):
        raise ConfigError("--worker-id is malformed", code="worker_id_invalid")
    if security_mode(environ) == SECURE and args.allow_unsupported_platform:
        # CA-MS-04 P3 (PROC-01 secondary aspect, AT-31): the development escape hatch is refused in secure mode.
        raise ConfigError("secure mode refuses --allow-unsupported-platform", code="unsupported_platform_refused")
    try:
        # CA-MS-04 P3/P4: secure mode runs every adapter through the isolation launcher, or refuses to start.
        isolation = ISO.DEFAULT_POLICY if security_mode(environ) == SECURE else None
        runtime = RT.AdapterRuntime(allow_unsupported_platform=args.allow_unsupported_platform, isolation=isolation)
    except RT.RuntimeConfigError as exc:
        raise ConfigError(str(exc), code=getattr(exc, "code", "runtime_configuration_invalid")) from None
    registry, manifests, adapter_id = approved_adapters()
    step = worker_step(tenants, args.worker_id, runtime, registry, manifests, {adapter_id: args.adapter_entry},
                       lease, shutdown, observer)
    return _run_polling("worker", args, environ, observer, shutdown, step,
                        dict(worker_id=args.worker_id, tenants=[tenant_ref(t) for t in tenants], lease_seconds=lease,
                             adapter_entry=args.adapter_entry,
                             unsupported_platform=os.name not in RT.SUPPORTED_PLATFORMS))


# ------------------------------------------------------------------------------------------------ relay

class ConsumerError(RuntimeError):
    """The local test consumer cannot accept deliveries safely; nothing is acknowledged. Only ``code`` (from
    ``observability.CONSUMER_REASONS``) is logged."""

    def __init__(self, message, code="consumer_failed"):
        super().__init__(message)
        self.code = code


class FileConsumer:
    """Controlled local test consumer: appends each delivery as one JSON line and applies events idempotently.

    Delivery is at-least-once, so the consumer de-duplicates by ``event_id``: a redelivered event is recorded
    with ``"duplicate": true`` and not applied again. Tenants appear only as opaque references. No external
    system is contacted.

    Safety rules (final integration gate):

    * Single writer. The consumer holds an exclusive OS lock on ``<file>.lock`` for its whole life; a second
      consumer of the same file, in this or another process, is refused. The OS drops the lock when the
      holder dies, so a killed relay never blocks its successor.
    * Durable before acknowledged. A record is written as one line, flushed and fsynced before ``deliver``
      returns. If any of that fails, ``deliver`` raises, the relay's transaction rolls back (nothing is marked
      published), the partial bytes are cut off where possible, and this consumer accepts nothing more: its
      on-disk state is uncertain until a restart re-reads it.
    * Recovery. Only line-terminated records count as delivered. An unterminated final record (an append cut
      short) is moved, byte for byte, to a new ``<file>.incomplete-<n>`` file and then cut from the file; its
      event was never acknowledged, so the relay delivers it again. Committed records are never rewritten or
      discarded: a terminated record that is not a valid delivery record fails closed (``ConsumerError``) and
      leaves every file untouched.
    """

    FIELDS = frozenset({"event_id", "job_id", "event_type", "tenant_ref", "payload", "duplicate"})

    def __init__(self, path):
        self.path = Path(path)
        self.applied = set()
        self.duplicates = 0
        self.recovered_incomplete = 0
        self._broken = False
        self._fh = None
        self._lock = _lock_exclusive(self.path.with_name(self.path.name + ".lock"))
        try:
            self._recover()
            self._fh = open(self.path, "ab")
        except BaseException:
            self.close()
            raise

    def _recover(self):
        data = self.path.read_bytes() if self.path.exists() else b""
        end = data.rfind(b"\n") + 1
        committed, tail = data[:end], data[end:]
        applied = set()
        for number, line in enumerate(committed.splitlines(), 1):
            record = _delivery_record(line)
            if record is None:
                raise ConsumerError(f"consumer record {number} is not a valid delivery record; refusing to continue", code="consumer_record_invalid")
            if not record["duplicate"]:
                applied.add(record["event_id"])
        if tail:
            n = 0
            while True:  # keep the incomplete bytes in a new file before cutting them from the consumer file
                n += 1
                aside = self.path.with_name(f"{self.path.name}.incomplete-{n}")
                try:
                    with open(aside, "xb") as fh:
                        fh.write(tail)
                        fh.flush()
                        os.fsync(fh.fileno())
                    break
                except FileExistsError:
                    continue
            with open(self.path, "r+b") as fh:
                fh.truncate(end)
                fh.flush()
                os.fsync(fh.fileno())
            self.recovered_incomplete = 1
        self.applied = applied

    def deliver(self, event):
        if self._broken or self._fh is None:
            raise ConsumerError("the consumer stopped after an uncertain write; restart to recover", code="consumer_write_uncertain")
        duplicate = event.event_id in self.applied
        record = {"event_id": event.event_id, "job_id": event.job_id, "event_type": event.event_type,
                  "tenant_ref": tenant_ref(event.tenant_id), "payload": event.payload, "duplicate": duplicate}
        line = (json.dumps(record, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8")
        start = self._fh.tell()
        try:
            self._fh.write(line)
            self._fh.flush()
            os.fsync(self._fh.fileno())
        except OSError:
            self._broken = True
            try:  # best effort: cut the uncertain record; a restart quarantines whatever is left unterminated
                self._fh.truncate(start)
                self._fh.flush()
            except OSError:
                pass
            raise ConsumerError("a delivery could not be made durable; it is not acknowledged", code="consumer_not_durable") from None
        if duplicate:
            self.duplicates += 1
        else:
            self.applied.add(event.event_id)

    def close(self):
        if self._fh is not None:
            self._fh.close()
            self._fh = None
        if self._lock is not None:
            _unlock(self._lock)
            self._lock = None


def _delivery_record(line):
    try:
        record = json.loads(line.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    if (not isinstance(record, dict) or set(record) != FileConsumer.FIELDS or not isinstance(record["event_id"], str)
            or not isinstance(record["duplicate"], bool)):
        return None
    return record


def _lock_exclusive(lock_path):
    fh = open(lock_path, "a+b")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        raise ConsumerError("the consumer file is in use by another consumer (single writer only)", code="consumer_in_use") from None
    return fh


def _unlock(fh):
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
    except OSError:
        pass
    fh.close()  # closing also releases a POSIX flock


def read_consumer(path):
    """Every committed (line-terminated) delivery record of a ``FileConsumer`` file, in order."""
    p = Path(path)
    if not p.exists():
        return []
    data = p.read_bytes()
    return [json.loads(line) for line in data[:data.rfind(b"\n") + 1].decode("utf-8").splitlines()]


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
        raise ConfigError("--consumer-file is required (the local test consumer; no external delivery)", code="consumer_file_missing")
    try:
        consumer = FileConsumer(args.consumer_file)
    except ConsumerError as exc:
        raise ConfigError(str(exc), code=exc.code) from None  # e.g. consumer_in_use
    except OSError:
        raise ConfigError("--consumer-file is not a readable consumer file", code="consumer_file_unreadable") from None
    try:
        if consumer.recovered_incomplete:
            observer.log("warning", "consumer_incomplete_record_quarantined", count=consumer.recovered_incomplete)
        step = relay_step(tenants, consumer, batch, shutdown, observer)
        try:
            code = _run_polling("relay", args, environ, observer, shutdown, step,
                                dict(tenants=[tenant_ref(t) for t in tenants], batch=batch))
        except ConsumerError as exc:  # the batch was rolled back: nothing it held is marked published
            observer.log("error", "consumer_error", reason=exc.code)
            code = EXIT_CONSUMER
        observer.log("info", "consumer_summary", applied=len(consumer.applied), duplicates=consumer.duplicates)
        return code
    finally:
        consumer.close()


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
        raise ConfigError("--grants is required", code="grants_missing")
    probe = connector("api", environ)  # refuses an unexpected identity with ConfigError (exit 2)
    try:
        probe().close()  # checked before the port is bound: a wrong identity never serves a request
    except Exception as exc:  # noqa: BLE001 - only database errors are handled here
        if not is_db_error(exc):
            raise
        observer.log("error", "database_unavailable", role="api", sqlstate=exc.sqlstate)
        return EXIT_DB_UNAVAILABLE if transient(exc) else EXIT_DB_ERROR
    from ..api import server as api_server  # imports the database driver: only after the configuration is valid
    from ..api.transport import LOOPBACK as API_LOOPBACK
    connect = connector("api", environ, refuse=_refused_as_unavailable)  # every request's connection is checked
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
        observer.log("error", "configuration_error", role=args.role, reason=exc.code)
        return EXIT_CONFIG
    except KeyboardInterrupt:
        observer.log("warning", "interrupted", role=args.role)
        return EXIT_INTERRUPTED


if __name__ == "__main__":
    sys.exit(main())
