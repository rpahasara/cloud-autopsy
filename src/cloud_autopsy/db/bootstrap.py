"""Development and test bootstrap for a disposable synthetic database (never for shared databases).

Run once per session as the container's bootstrap superuser. It creates the roles in ``ROLES`` (ten
historical roles plus, since CA-MS-03, four platform roles) with
random per-session passwords written to a private directory outside Git, and creates a database
owned by ``ca_owner``. Passwords are sent to the server only as SCRAM-SHA-256 verifiers computed
here, so no plaintext password appears in any SQL statement or server log.
"""

import base64
import hashlib
import hmac
import os
import re
import secrets
from pathlib import Path

ROLES = {
    # role: (login, member of ca_owner for SET ROLE only)
    "ca_owner": (False, False),
    "ca_migrator": (True, True),
    "ca_planner": (True, False),
    "ca_ingest": (True, False),
    "ca_sealer": (True, False),
    "ca_reader": (True, False),
    "ca_evaluator": (True, False),
    "ca_lifecycle": (True, False),
    "ca_engine": (True, False),  # CA-P2-005a: reads sealed runs only, through views
    "ca_result_writer": (True, False),  # CA-P2-006a: inserts investigation results only
    # CA-MS-03 (migration 0011, schema ca_platform only; none has any privilege on schema ca):
    "ca_platform_admin": (True, False),  # registers tenants and provider bindings
    "ca_platform_app": (True, False),  # reads bindings, records resource identities, enqueues jobs
    "ca_worker": (True, False),  # claims, completes and fails jobs; writes outbox events
    "ca_relay": (True, False),  # publishes outbox events and marks them published
}
RUNTIME_SETTINGS = {"search_path": "ca, pg_catalog", "statement_timeout": "30s", "lock_timeout": "5s",
                    "idle_in_transaction_session_timeout": "60s"}
ROLE_SETTINGS = {"ca_engine": {"default_transaction_read_only": "on"}}
_VERIFIER = re.compile(r"SCRAM-SHA-256\$[0-9]+:[A-Za-z0-9+/=]+\$[A-Za-z0-9+/=]+:[A-Za-z0-9+/=]+")
_DB_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")
SCRAM_ITERATIONS = 4096


def scram_verifier(password, salt=None, iterations=SCRAM_ITERATIONS):
    """RFC 5802 / RFC 7677 SCRAM-SHA-256 verifier in PostgreSQL's stored format."""
    salt = salt or secrets.token_bytes(16)
    salted = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    client_key = hmac.new(salted, b"Client Key", hashlib.sha256).digest()
    stored_key = hashlib.sha256(client_key).digest()
    server_key = hmac.new(salted, b"Server Key", hashlib.sha256).digest()
    b64 = lambda b: base64.b64encode(b).decode("ascii")  # noqa: E731
    return f"SCRAM-SHA-256${iterations}:{b64(salt)}${b64(stored_key)}:{b64(server_key)}"


def _write_secret(directory, name, value):
    path = Path(directory) / f"{name}.password"
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_BINARY", 0), 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as fh:
        fh.write(value)
    return path


MIGRATION_ROLE = "ca_migrator"


def bootstrap_roles(superuser_db, secret_dir, migration_secret_dir=None, per_role_dirs=False):
    """Create or reset the roles in ``ROLES``; return {role: password} (also written to ``secret_dir``).

    CA-MS-04 P1 (credential separation). Historical default: every password in ``secret_dir``. With
    ``migration_secret_dir`` the migrator's password is written only there (it must be another directory),
    so no runtime credential directory holds it. With ``per_role_dirs`` each runtime role's password is
    written to its own private subdirectory ``secret_dir/<role>/`` (mode 0700), the layout the secure
    operating mode of the process roles requires. The directories are separated by path only: separation
    that a process cannot bypass needs one OS user per process role owning its directory (CA4-GPT-006), which
    a deployment provides; secure mode refuses to start when another role's credential is readable.
    """
    if migration_secret_dir is not None and os.path.realpath(migration_secret_dir) == os.path.realpath(secret_dir):
        raise ValueError("the migration credential directory must differ from the runtime one")
    if per_role_dirs and migration_secret_dir is None:
        # CA4-GPT-006: the secure layout never places the migrator's credential beside the runtime roles'.
        raise ValueError("per-role credential directories require a separate migration credential directory")
    passwords = {}
    for role, (login, owner_member) in ROLES.items():
        exists = superuser_db.one("SELECT 1 FROM pg_roles WHERE rolname = :r", r=role)
        attrs = "NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT " + \
            ("LOGIN" if login else "NOLOGIN")
        superuser_db.run(f"{'ALTER' if exists else 'CREATE'} ROLE {role} WITH {attrs}")
        if login:
            password = secrets.token_urlsafe(32)
            verifier = scram_verifier(password)
            if not _VERIFIER.fullmatch(verifier):
                raise RuntimeError("unexpected verifier format")
            superuser_db.run(f"ALTER ROLE {role} WITH PASSWORD '{verifier}'")
            passwords[role] = password
            if role == MIGRATION_ROLE and migration_secret_dir is not None:
                _write_secret(migration_secret_dir, role, password)
            elif per_role_dirs:
                own = Path(secret_dir) / role
                own.mkdir(mode=0o700, exist_ok=True)
                os.chmod(own, 0o700)
                _write_secret(own, role, password)
            else:
                _write_secret(secret_dir, role, password)
        if owner_member:
            superuser_db.run(f"GRANT ca_owner TO {role} WITH INHERIT FALSE, SET TRUE")
    return passwords


def create_database(superuser_db, name):
    """Create a fresh database owned by ca_owner and restrict who may connect."""
    if not _DB_NAME.fullmatch(name):
        raise ValueError("database name must match [a-z][a-z0-9_]{0,62}")
    superuser_db.run(f"CREATE DATABASE {name} OWNER ca_owner ENCODING 'UTF8' TEMPLATE template0")
    superuser_db.run(f"REVOKE ALL ON DATABASE {name} FROM PUBLIC")
    runtime = [r for r, (login, _) in ROLES.items() if login]
    superuser_db.run(f"GRANT CONNECT ON DATABASE {name} TO {', '.join(runtime)}")
    for role in runtime:
        for key, value in {**RUNTIME_SETTINGS, **ROLE_SETTINGS.get(role, {})}.items():
            superuser_db.run(f"ALTER ROLE {role} IN DATABASE {name} SET {key} = '{value}'")


def harden_database(superuser_db_in_new_database):
    """Run inside the new database: nobody but the owner may create objects in public."""
    superuser_db_in_new_database.run("REVOKE ALL ON SCHEMA public FROM PUBLIC")


def drop_database(superuser_db, name):
    if not _DB_NAME.fullmatch(name):
        raise ValueError("invalid database name")
    superuser_db.run(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
