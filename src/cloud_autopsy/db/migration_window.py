"""Migration privilege window (CA-MS-04 P1, ROLE-02, AT-07, AT-07b; CA4-GPT-001). Synthetic, disposable
databases only.

Outside a window ``ca_migrator`` holds no usable privilege: it is ``NOLOGIN`` and its membership of
``ca_owner`` is revoked, so it can neither log in nor ``SET ROLE ca_owner``. ``open_window`` restores
``LOGIN`` and the membership (``INHERIT FALSE, SET TRUE``, as at bootstrap). ``close_window``:

1. sets ``NOLOGIN`` and revokes the membership (new logins and new ``SET ROLE`` are refused);
2. terminates every remaining ``ca_migrator`` backend (``pg_terminate_backend``), because neither
   ``NOLOGIN`` nor ``VALID UNTIL`` ends a session that is already open;
3. verifies, within a bounded wait, that the role cannot log in, holds no ``ca_owner`` membership and has
   no backend left, retrying each revocation step inside that wait.

Failure handling (CA4-GPT-001). Privileges are revoked whenever the controller can do so:

* a failure while opening (a partial activation, or an audit callback that fails) closes the window again
  before the error is raised;
* ``migrate_in_window`` closes the window after a failure to connect the migrator, a failing migration, a
  failing audit callback or a failing migrator-connection close;
* a closure that cannot be verified raises ``MigrationWindowCritical`` and records a persistent critical marker
  on the migrator role (a role comment, cluster-wide). While the marker is present ``open_window`` and
  ``migrate_in_window`` refuse to run; ``recover`` closes and verifies again and only then clears it. If the
  controller connection itself is lost, the marker may not be written: the next ``migrate_in_window`` still
  finds the window open and closes it before opening a new one (controller-crash recovery);
* concurrent ``migrate_in_window`` calls are refused (``MigrationWindowBusy``) by a session-level advisory lock
  on the controller connection; a controller that crashes releases its lock with its connection.

``VALID UNTIL`` is not used as the control: it limits password authentication only and ends no session.
The controller connection is a cluster role allowed to alter roles and signal backends (in the disposable
test environment, the container's bootstrap superuser). Every transition returns a record suitable for the
platform audit log (P7); the caller may pass ``audit`` to have it appended. Roles are cluster-wide: a
window opened or closed here applies to every database of the cluster.
"""

import time

MIGRATOR = "ca_migrator"
OWNER = "ca_owner"
CLOSE_WAIT_SECONDS = 5.0
WINDOW_LOCK = 7238471000015
CRITICAL_MARK = "ca-migration-window:critical"


class MigrationWindowError(RuntimeError):
    """The window could not be opened or closed, or its state could not be verified."""


class MigrationWindowCritical(MigrationWindowError):
    """Closure could not be verified: privileges may remain. Further windows are refused until ``recover``."""


class MigrationWindowBusy(MigrationWindowError):
    """Another controller is running a migration window."""


def state(controller):
    """{'login': bool, 'owner_set': bool, 'backends': int} for ``ca_migrator``, read by the controller."""
    row = controller.one(
        "SELECT r.rolcanlogin, "
        "EXISTS (SELECT 1 FROM pg_auth_members m JOIN pg_roles o ON o.oid = m.roleid "
        "        WHERE m.member = r.oid AND o.rolname = :o AND m.set_option), "
        "(SELECT count(*) FROM pg_stat_activity a WHERE a.usename = :m AND a.pid <> pg_backend_pid()) "
        "FROM pg_roles r WHERE r.rolname = :m", m=MIGRATOR, o=OWNER)
    if row is None:
        raise MigrationWindowError("the migrator role does not exist")
    return {"login": bool(row[0]), "owner_set": bool(row[1]), "backends": int(row[2])}


def critical(controller):
    """True while an unverified closure is recorded on the migrator role."""
    row = controller.one("SELECT shobj_description(r.oid, 'pg_authid') FROM pg_roles r WHERE r.rolname = :m",
                         m=MIGRATOR)
    return row is not None and row[0] == CRITICAL_MARK


def _set_critical(controller):
    try:
        controller.run(f"COMMENT ON ROLE {MIGRATOR} IS '{CRITICAL_MARK}'")
        return True
    except Exception:  # noqa: BLE001 - best effort: the caller raises MigrationWindowCritical regardless
        return False


def _refuse_if_critical(controller):
    if critical(controller):
        raise MigrationWindowCritical("a previous closure of the migration window was not verified; "
                                      "run recover() before opening another window")


def open_window(controller, audit=None):
    _refuse_if_critical(controller)
    try:
        controller.run(f"ALTER ROLE {MIGRATOR} WITH LOGIN")
        controller.run(f"GRANT {OWNER} TO {MIGRATOR} WITH INHERIT FALSE, SET TRUE")
        after = state(controller)
        if not (after["login"] and after["owner_set"]):
            raise MigrationWindowError("the migration window did not open")
    except Exception as exc:
        close_window(controller)  # partial activation: revoke again (raises MigrationWindowCritical if it cannot)
        raise MigrationWindowError("the migration window could not be opened; it was closed again") from exc
    record = {"event": "migration_window.opened", "state": after}
    if audit is not None:
        try:
            audit(record)
        except Exception as exc:
            close_window(controller)
            raise MigrationWindowError("the opening could not be audited; the window was closed again") from exc
    return record


def close_window(controller, audit=None, wait_seconds=CLOSE_WAIT_SECONDS, recovered=False):
    terminated = 0
    deadline = time.monotonic() + wait_seconds
    failure = None
    while True:
        try:
            controller.run(f"ALTER ROLE {MIGRATOR} WITH NOLOGIN")
            if state(controller)["owner_set"]:
                controller.run(f"REVOKE {OWNER} FROM {MIGRATOR}")
            rows = controller.run("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                                  "WHERE usename = :m AND pid <> pg_backend_pid()", m=MIGRATOR)
            terminated += sum(1 for (ok,) in rows if ok)
            after = state(controller)
            if not after["login"] and not after["owner_set"] and after["backends"] == 0:
                break
            failure = MigrationWindowError(f"the migration window did not close: {after}")
        except Exception as exc:  # noqa: BLE001 - retried within the bounded wait, then critical
            failure = exc
        if time.monotonic() >= deadline:
            marked = _set_critical(controller)
            raise MigrationWindowCritical(
                "closure of the migration window could not be verified; privileges may remain. "
                + ("Further windows are refused until recover() verifies a closed state."
                   if marked else "The critical marker could not be recorded either.")) from failure
        time.sleep(0.05)
    record = {"event": "migration_window.closed", "terminated_sessions": terminated, "state": after}
    if recovered:
        record["recovered"] = True
    if audit is not None:
        try:
            audit(record)
        except Exception as exc:
            raise MigrationWindowError("the window was closed and verified, but the closure could not be "
                                       "audited") from exc
    return record


def recover(controller, audit=None, wait_seconds=CLOSE_WAIT_SECONDS):
    """Close and verify the window (whatever state a crash or failure left), then clear the critical marker."""
    record = close_window(controller, None, wait_seconds, recovered=True)
    if critical(controller):
        controller.run(f"COMMENT ON ROLE {MIGRATOR} IS NULL")
    if audit is not None:
        audit(record)
    return record


def migrate_in_window(controller, connect_migrator, apply, audit=None):
    """Open a window, run ``apply(connect_migrator())``, and always close the window afterwards.

    Returns (applied filenames, open record, close record). Refused while another controller runs a window or
    while a critical closure is recorded. A window left open by a crashed controller is closed (and verified)
    before the new one opens. If the migrations fail, the window is still closed and the failure is raised; if
    closing cannot be verified, ``MigrationWindowCritical`` is raised.
    """
    if not controller.one("SELECT pg_try_advisory_lock(:k)", k=WINDOW_LOCK)[0]:
        raise MigrationWindowBusy("another controller is running a migration window")
    try:
        _refuse_if_critical(controller)
        if any(state(controller)[k] for k in ("login", "owner_set", "backends")):
            close_window(controller, audit, recovered=True)  # left open by a crashed controller or by hand
        opened = open_window(controller, audit)
        db, close_failed = None, False
        try:
            db = connect_migrator()
            applied = apply(db)
            if audit is not None:
                audit({"event": "migration_window.applied", "migrations": list(applied)})
        finally:
            if db is not None:
                try:
                    db.close()
                except Exception:  # noqa: BLE001 - the window is closed below either way, and the close recorded
                    close_failed = True
            closed = close_window(controller, _with(audit) if close_failed else audit)
            if close_failed:
                closed["migrator_close_failed"] = True
        return applied, opened, closed
    finally:
        try:
            controller.one("SELECT pg_advisory_unlock(:k)", k=WINDOW_LOCK)
        except Exception:  # noqa: BLE001 - a lost controller connection releases the lock itself
            pass


def _with(audit):
    """The audit callback, recording that the migrator connection did not close cleanly."""
    if audit is None:
        return None

    def record(entry):
        audit(dict(entry, migrator_close_failed=True))
    return record
