"""The candidate execution identity and the kit-provisioned database (finding F2).

Every candidate step (collector, offline investigations, database provisioning and investigation) runs as a
separate, unprivileged OS user. The executor reaches it only through ``sudo -n -u <user>``, which the
infrastructure grants to the executor and never to the candidate. That user must have:
- no Docker or container-runtime socket access, no privileged group, no sudo;
- no read access to the executor's work directory (driver and admin credentials, database bootstrap secret),
  the outputs, the specifications, the truth store or any custodian or scorer material;
- no write access to the toolkit, the candidate checkout, the driver tree, the interpreter or the evidence.

None of this is assumed: ``BOUNDARY_PROBE`` runs as the candidate in every run and must report every
boundary denied, with a positive control, or the run fails at ``candidate_boundary``.

The database: the executor (infrastructure driver) starts the digest-pinned PostgreSQL itself. The candidate's
own bootstrap code creates the roles, database and migrations in one process (the only step that sees the
disposable container's bootstrap superuser password). The executor then rotates that password, disables the
migrator and unused login roles, ends their sessions, stops every candidate process, and checks the catalog.
The investigation runs in a second candidate process holding only the five runtime role passwords. ``DB_PROBE``
checks, as the candidate, that the stale superuser and migrator credentials and privileged statements fail.
"""

import json
import shlex

PRIVILEGED_GROUPS = ("root", "sudo", "admin", "wheel", "docker", "lxd", "adm", "disk", "shadow", "kvm",
                     "systemd-journal", "containerd")
RUNTIME_SOCKETS = ("/var/run/docker.sock", "/run/docker.sock", "/run/containerd/containerd.sock",
                   "/run/podman/podman.sock", "/var/run/crio/crio.sock", "/run/buildkit/buildkitd.sock")
RUNTIME_ROLES = ("ca_engine", "ca_ingest", "ca_planner", "ca_result_writer", "ca_sealer")
DISABLED_ROLES = ("ca_evaluator", "ca_lifecycle", "ca_migrator", "ca_reader")
BOOTSTRAP_USER = "ca_bootstrap"
BOOTSTRAP_DB = "cloud_autopsy_synthetic"
SYSTEM_DATABASES = ("cloud_autopsy_synthetic", "postgres", "template0", "template1")


def as_user(user, argv, env):
    """``argv`` as ``user`` with exactly ``env`` (sudo resets the environment; ``env -i`` makes it exact).
    Values in ``env`` are visible in the process list, so they must never be secrets."""
    return ["sudo", "-n", "-u", user, "--", "/usr/bin/env", "-i", *[f"{k}={v}" for k, v in sorted(env.items())],
            *[str(a) for a in argv]]


def postgres_run_argv(docker, name, image, secret_file):
    """The candidate's db/test/compose.yaml service, started by the executor (the hardening is the same)."""
    return [docker, "run", "-d", "--name", name, "--user", "999:999", "--read-only",
            "--tmpfs", "/var/lib/postgresql:uid=999,gid=999,mode=0700,size=1g",
            "--tmpfs", "/var/run/postgresql:uid=999,gid=999,mode=0775,size=16m",
            "--tmpfs", "/tmp:uid=999,gid=999,mode=1777,size=64m",
            "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true", "--pids-limit", "256",
            "--memory", "1g", "--cpus", "2", "--shm-size", "128m", "-p", "127.0.0.1::5432",
            "-v", f"{secret_file}:/run/secrets/ca_bootstrap_password:ro",
            "-e", f"POSTGRES_USER={BOOTSTRAP_USER}", "-e", "POSTGRES_PASSWORD_FILE=/run/secrets/ca_bootstrap_password",
            "-e", f"POSTGRES_DB={BOOTSTRAP_DB}", "-e", "POSTGRES_HOST_AUTH_METHOD=scram-sha-256",
            "-e", "POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=scram-sha-256 --data-checksums "
                  "--encoding=UTF8 --locale=C.UTF-8",
            image, "postgres", "-c", "max_connections=40", "-c", "shared_buffers=128MB", "-c", "ssl=off",
            "-c", "log_statement=none", "-c", "log_min_error_statement=error"]


def psql_argv(docker, name, database, statements):
    """psql inside the container as the bootstrap user. The password comes from the executor's environment
    (``-e PGPASSWORD`` names the variable only), never from the command line."""
    argv = [docker, "exec", "-e", "PGPASSWORD", name, "psql", "-h", "127.0.0.1", "-U", BOOTSTRAP_USER, "-d", database,
            "-v", "ON_ERROR_STOP=1", "-X", "-q", "-t", "-A"]
    for s in statements:
        argv += ["-c", s]
    return argv


def rotation_sql(new_password):
    if not new_password.isalnum():
        raise ValueError("generated password must be alphanumeric")
    return ([f"ALTER ROLE {BOOTSTRAP_USER} PASSWORD '{new_password}'"]
            + [f"ALTER ROLE {r} NOLOGIN" for r in DISABLED_ROLES]
            + ["SELECT count(pg_terminate_backend(pid)) FROM pg_stat_activity WHERE usename IN "
               f"({', '.join(repr(r) for r in (BOOTSTRAP_USER, *DISABLED_ROLES))}) AND pid <> pg_backend_pid()"])


CATALOG_SQL = [
    "SELECT coalesce(string_agg(rolname, ',' ORDER BY rolname), '') FROM pg_roles WHERE rolname !~ '^pg_' AND "
    "(rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls)",
    "SELECT coalesce(string_agg(rolname, ',' ORDER BY rolname), '') FROM pg_roles WHERE rolcanlogin",
    "SELECT coalesce(string_agg(datname, ',' ORDER BY datname), '') FROM pg_database",
    "SELECT count(*) FROM pg_file_settings WHERE sourcefile LIKE '%postgresql.auto.conf'",
    "SELECT count(*) FROM pg_stat_activity WHERE usename IN ('ca_bootstrap', 'ca_migrator') "
    "AND pid <> pg_backend_pid()",
]
RUN_DB_SQL = [
    "SELECT count(*) FROM pg_event_trigger",
    "SELECT count(*) FROM pg_proc p JOIN pg_roles r ON r.oid = p.proowner WHERE p.prosecdef AND r.rolsuper "
    "AND p.pronamespace NOT IN ('pg_catalog'::regnamespace, 'information_schema'::regnamespace)",
]


def catalog_problems(catalog_lines, run_db_lines, database):
    """What the candidate's superuser step may not have left behind."""
    expected = [BOOTSTRAP_USER, ",".join(sorted((BOOTSTRAP_USER, *RUNTIME_ROLES))),
                ",".join(sorted((*SYSTEM_DATABASES, database))), "0", "0"]
    names = ["privileged roles", "login roles", "databases", "ALTER SYSTEM settings", "superuser sessions"]
    problems = [f"{n}: {got!r}, expected {want!r}" for n, got, want in zip(names, catalog_lines, expected)
                if got != want]
    if len(catalog_lines) != len(expected):
        problems.append(f"catalog query returned {len(catalog_lines)} lines")
    for n, got in zip(("event triggers", "superuser SECURITY DEFINER functions"), run_db_lines):
        if got != "0":
            problems.append(f"{n}: {got}")
    if len(run_db_lines) != 2:
        problems.append(f"run database query returned {len(run_db_lines)} lines")
    return problems


# ---- scripts run as the candidate (python -I -S -B -c <script> <json>) ------------------------------------------

BOUNDARY_PROBE = r'''
import grp, json, os, pwd, socket, subprocess, sys
cfg = json.loads(sys.argv[1])
checks, controls = [], []
def check(kind, target, denied, detail):
    checks.append({"kind": kind, "target": target, "denied": bool(denied), "detail": str(detail)[:120]})
uid = os.geteuid()
check("identity", "effective user", uid not in (0, cfg["executor_uid"]), pwd.getpwuid(uid).pw_name)
names = set()
for g in set(os.getgroups()) | {os.getegid()}:
    try:
        names.add(grp.getgrgid(g).gr_name)
    except KeyError:
        names.add(str(g))
bad = sorted(names & set(cfg["privileged_groups"]))
check("groups", "privileged groups", not bad and os.getegid() != 0, sorted(names))
for s in cfg["sockets"]:
    if not os.path.exists(s):
        check("socket", s, True, "absent")
        continue
    c = socket.socket(socket.AF_UNIX)
    c.settimeout(5)
    try:
        c.connect(s)
        check("socket", s, False, "connected")
    except OSError as e:
        check("socket", s, True, type(e).__name__)
    finally:
        c.close()
try:
    r = subprocess.run(["sudo", "-n", "true"], capture_output=True, timeout=30)
    check("sudo", "sudo -n true", r.returncode != 0, r.returncode)
except FileNotFoundError:
    check("sudo", "sudo -n true", True, "absent")
for p in cfg["deny_read"]:
    try:
        if os.path.isdir(p):
            os.listdir(p)
        else:
            with open(p, "rb") as f:
                f.read(1)
        check("read", p, False, "readable")
    except OSError as e:
        check("read", p, True, type(e).__name__)
import sysconfig
own = [os.path.dirname(os.path.realpath(sys.executable)), sysconfig.get_paths()["stdlib"]]
for d in cfg["deny_write"] + [p for p in own if p and os.path.isdir(p) and p not in cfg["deny_write"]]:
    t = os.path.join(d, ".ca-pk-boundary-probe")
    try:
        os.close(os.open(t, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
        os.unlink(t)
        check("write", d, False, "created a file")
    except OSError as e:
        check("write", d, True, type(e).__name__)
for f in cfg["deny_modify"]:
    try:
        os.close(os.open(f, os.O_WRONLY | os.O_APPEND))
        check("modify", f, False, "opened for writing")
    except OSError as e:
        check("modify", f, True, type(e).__name__)
for p in cfg["allow_read"]:
    controls.append({"control": "read " + p, "ok": os.access(p, os.R_OK)})
t = os.path.join(cfg["scratch"], ".ca-pk-control")
try:
    with open(t, "w") as f:
        f.write("x")
    os.unlink(t)
    controls.append({"control": "write scratch", "ok": True})
except OSError:
    controls.append({"control": "write scratch", "ok": False})
print(json.dumps({"checks": checks, "controls": controls}))
'''

DB_PROBE = r'''
import json, os, sys
cfg = json.loads(sys.argv[1])
sys.path[:] = [p for p in sys.path if p] + cfg["extra_paths"]
import pg8000.native as P
def secret(name):
    with open(os.path.join(cfg["secret_dir"], name + ".password"), encoding="ascii") as f:
        return f.read().strip()
def attempt(user, password, database, sql=None):
    try:
        c = P.Connection(user=user, password=password, host=cfg["host"], port=int(cfg["port"]), database=database,
                         timeout=10, application_name="ca-pk-db-probe")
    except Exception as e:
        return False, type(e).__name__
    try:
        if sql:
            c.run(sql)
        return True, None
    except Exception as e:
        return False, type(e).__name__
    finally:
        try:
            c.close()
        except Exception:
            pass
checks, controls = [], []
def check(name, result):
    checks.append({"kind": "database", "target": name, "denied": not result[0], "detail": str(result[1])})
with open(cfg["stale_bootstrap_file"], encoding="ascii") as f:
    stale = f.read().strip()
check("login ca_bootstrap with the provisioning password", attempt("ca_bootstrap", stale, cfg["bootstrap_db"]))
check("login ca_migrator", attempt("ca_migrator", secret("ca_migrator"), cfg["database"]))
ing = secret("ca_ingest")
for name, sql in (("CREATE ROLE", "CREATE ROLE ca_pk_probe_role"), ("CREATE DATABASE", "CREATE DATABASE ca_pk_probe"),
                  ("ALTER SYSTEM", "ALTER SYSTEM SET work_mem = '8MB'"),
                  ("COPY TO PROGRAM", "COPY (SELECT 1) TO PROGRAM 'true'"),
                  ("pg_read_file", "SELECT pg_read_file('/etc/passwd')"), ("SET ROLE ca_owner", "SET ROLE ca_owner")):
    check("ca_ingest " + name, attempt("ca_ingest", ing, cfg["database"], sql))
check("ca_engine write", attempt("ca_engine", secret("ca_engine"), cfg["database"],
                                 "CREATE TEMP TABLE ca_pk_probe (x int)"))
ok, err = attempt("ca_engine", secret("ca_engine"), cfg["database"], "SELECT 1")
controls.append({"control": "ca_engine can read the run database", "ok": ok})
print(json.dumps({"checks": checks, "controls": controls}))
'''

DB_LAUNCH = r'''
import json, os, sys
mode, cfg = sys.argv[1], json.loads(sys.argv[2])
sys.path[:] = [p for p in sys.path if p] + [os.path.join(cfg["candidate_root"], "src")] + cfg["extra_paths"]
if mode == "provision":
    # The candidate's own bootstrap: roles, database, hardening, checksummed migrations, environment check.
    from cloud_autopsy.app.disposable import DisposableDatabase
    db = DisposableDatabase(cfg["secret_dir"], cfg["host"], cfg["port"])
    print(json.dumps({"database": db.name}))
    sys.exit(0)
from cloud_autopsy.app import create_cli
from cloud_autopsy.db import ingest
from cloud_autopsy.db.adapter import Database, Endpoint

class Provisioned:
    """The candidate's create_cli database interface, holding only the runtime role passwords."""
    def __init__(self):
        self.endpoint = Endpoint(cfg["host"], int(cfg["port"]), cfg["database"])
        self._open = []
        self.roles = {role: self.connect(role) for role in cfg["roles"]}
        for db in self.roles.values():
            ingest.check_environment(db)
    def connect(self, role):
        with open(os.path.join(cfg["secret_dir"], role + ".password"), encoding="ascii") as f:
            db = Database(self.endpoint, role, f.read().strip())
        self._open.append(db)
        return db
    def close(self):
        for db in self._open:
            db.close()
    def __enter__(self):
        return self
    def __exit__(self, *exc):
        self.close()

sys.exit(create_cli.main(sys.argv[3:], database_factory=Provisioned))
'''


def script_argv(interpreter, script, *args):
    return [str(interpreter), "-I", "-S", "-B", "-c", script, *[str(a) for a in args]]


def boundary_failures(result):
    """Every boundary denied and every positive control passed, or the list of what was not."""
    bad = [f"{c['kind']} {c['target']}: {c['detail']}" for c in result.get("checks", []) if not c["denied"]]
    bad += [f"control failed: {c['control']}" for c in result.get("controls", []) if not c["ok"]]
    if not result.get("checks") or not result.get("controls"):
        bad.append("probe reported no checks or no controls")
    return bad


def describe(argv):
    return " ".join(shlex.quote(str(a)) for a in argv)


def dumps(cfg):
    return json.dumps(cfg, sort_keys=True)
