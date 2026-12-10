"""Migration privilege window (CA-MS-04 P1, ROLE-02, AT-07, AT-07b). Synthetic, disposable databases only.

Outside a window ``ca_migrator`` holds no usable privilege: it is ``NOLOGIN`` and its membership of
``ca_owner`` is revoked, so it can neither log in nor ``SET ROLE ca_owner``. ``open_window`` restores
``LOGIN`` and the membership (``INHERIT FALSE, SET TRUE``, as at bootstrap). ``close_window``:

1. sets ``NOLOGIN`` and revokes the membership (new logins and new ``SET ROLE`` are refused);
2. terminates every remaining ``ca_migrator`` backend (``pg_terminate_backend``), because neither
   ``NOLOGIN`` nor ``VALID UNTIL`` ends a session that is already open;
3. verifies, within a bounded wait, that the role cannot log in, holds no ``ca_owner`` membership and has
   no backend left. A closure that cannot be verified raises ``MigrationWindowError``: never a warning.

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


class MigrationWindowError(RuntimeError):
    """The window could not be opened or closed, or its state could not be verified."""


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


def open_window(controller, audit=None):
    controller.run(f"ALTER ROLE {MIGRATOR} WITH LOGIN")
    controller.run(f"GRANT {OWNER} TO {MIGRATOR} WITH INHERIT FALSE, SET TRUE")
    after = state(controller)
    if not (after["login"] and after["owner_set"]):
        raise MigrationWindowError("the migration window did not open")
    record = {"event": "migration_window.opened", "state": after}
    if audit is not None:
        audit(record)
    return record


def close_window(controller, audit=None, wait_seconds=CLOSE_WAIT_SECONDS):
    controller.run(f"ALTER ROLE {MIGRATOR} WITH NOLOGIN")
    if state(controller)["owner_set"]:
        controller.run(f"REVOKE {OWNER} FROM {MIGRATOR}")
    terminated = 0
    deadline = time.monotonic() + wait_seconds
    while True:
        rows = controller.run("SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
                              "WHERE usename = :m AND pid <> pg_backend_pid()", m=MIGRATOR)
        terminated += sum(1 for (ok,) in rows if ok)
        after = state(controller)
        if not after["login"] and not after["owner_set"] and after["backends"] == 0:
            break
        if time.monotonic() >= deadline:
            raise MigrationWindowError(f"the migration window did not close: {after}")
        time.sleep(0.05)
    record = {"event": "migration_window.closed", "terminated_sessions": terminated, "state": after}
    if audit is not None:
        audit(record)
    return record


def migrate_in_window(controller, connect_migrator, apply, audit=None):
    """Open a window, run ``apply(connect_migrator())``, and always close the window afterwards.

    Returns (applied filenames, open record, close record). If the migrations fail, the window is still
    closed and the failure is raised; if closing fails, ``MigrationWindowError`` is raised.
    """
    opened = open_window(controller, audit)
    db = None
    try:
        db = connect_migrator()
        applied = apply(db)
        if audit is not None:
            audit({"event": "migration_window.applied", "migrations": list(applied)})
    finally:
        if db is not None:
            db.close()
        closed = close_window(controller, audit)
    return applied, opened, closed
