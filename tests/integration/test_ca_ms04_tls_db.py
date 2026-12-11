"""CA-MS-04 P2 (TLS-01, AT-08, AT-08b secure part): verified PostgreSQL TLS against a disposable server.

The test starts its own disposable PostgreSQL from the same digest-pinned image as db/test/compose.yaml,
hardened the same way (read-only root, tmpfs data, all capabilities dropped, no-new-privileges, loopback
port), with ``ssl=on`` and a ``pg_hba.conf`` that admits TCP clients only through ``hostssl``. The test
certificate authorities, server keys and certificates are generated per run with the runner's ``openssl``
(TR-01: test-only use; its exact version is printed below as the run's record) in a private temporary
directory that is deleted afterwards. No key or certificate is committed or logged; the admin password is
random per run and never printed.

Cases: verified TLS on loopback (by IP address and by name) and the secure-mode process-role connector end
to end; wrong CA; wrong host name; expired certificate; protocol downgrade below the client minimum; server
with TLS off. Every failure case is refused with no plaintext fallback, and a positive control after each
case shows that the refusal came from the case, not from a broken server.
"""

import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
import unittest
import uuid
from pathlib import Path

import _db

if _db.AVAILABLE:
    from cloud_autopsy.app import roles
    from cloud_autopsy.db import tls
    from cloud_autopsy.db.adapter import Database, DbError, Endpoint

COMPOSE = _db.REPO / "db" / "test" / "compose.yaml"
REQUIRED = os.environ.get("CA_PG_REQUIRE") == "1"
ADMIN = "ca_tls_admin"
DATABASE = "ca_tls"
# Server TLS settings live in a configuration file, not on the command line: command-line settings would
# override ALTER SYSTEM, and the failure cases switch certificates and protocols with ALTER SYSTEM + reload.
SERVER_CONF = """listen_addresses = '*'
ssl = on
ssl_cert_file = '/certs/server.pem'
ssl_key_file = '/certs/server.key'
ssl_min_protocol_version = 'TLSv1.2'
hba_file = '/certs/pg_hba.conf'
log_statement = 'none'
"""
HBA = "local all all scram-sha-256\nhostssl all all 0.0.0.0/0 scram-sha-256\nhostssl all all ::/0 scram-sha-256\n"
CA_CONFIG = """[ca]
default_ca = CA_default
[CA_default]
database = index.txt
new_certs_dir = .
serial = serial
default_md = sha256
policy = policy_any
copy_extensions = copy
unique_subject = no
[policy_any]
commonName = supplied
"""


def _image():
    match = re.search(r"^\s*image:\s*(\S+@sha256:[0-9a-f]{64})\s*$", COMPOSE.read_text(encoding="utf-8"), re.M)
    if not match:
        raise RuntimeError("the pinned PostgreSQL image was not found in db/test/compose.yaml")
    return match.group(1)


def _prerequisites():
    missing = [tool for tool in ("docker", "openssl") if shutil.which(tool) is None]
    if os.name != "posix":
        missing.append("POSIX host")
    return missing


def _run(args, cwd=None, check=True):
    return subprocess.run(args, cwd=cwd, check=check, capture_output=True, text=True, timeout=120)


class Pki:
    """Per-run test PKI in a private directory: CA1 (trusted), CA2 (untrusted), server certificates."""

    def __init__(self, directory):
        self.d = Path(directory)
        self.ca("ca1")
        self.ca("ca2")
        self.leaf("server", "subjectAltName=DNS:localhost,IP:127.0.0.1")
        self.leaf("wronghost", "subjectAltName=DNS:wrong-host.invalid")
        self.leaf("expired", "subjectAltName=DNS:localhost,IP:127.0.0.1", expired=True)
        for key in self.d.glob("*.key"):
            os.chmod(key, 0o600)

    def ossl(self, *args):
        _run(["openssl", *args], cwd=self.d)

    def ca(self, name):
        self.ossl("req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                  "-keyout", f"{name}.key", "-out", f"{name}.pem", "-days", "2", "-subj", f"/CN=ca-ms04-test-{name}",
                  "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")

    def leaf(self, name, san, expired=False):
        self.ossl("req", "-new", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes",
                  "-keyout", f"{name}.key", "-out", f"{name}.csr", "-subj", f"/CN=ca-ms04-test-{name}", "-addext", san)
        if expired:
            (self.d / "ca.cnf").write_text(CA_CONFIG, encoding="ascii")
            (self.d / "index.txt").write_text("", encoding="ascii")
            (self.d / "serial").write_text("1000\n", encoding="ascii")
            self.ossl("ca", "-batch", "-config", "ca.cnf", "-cert", "ca1.pem", "-keyfile", "ca1.key", "-in",
                      f"{name}.csr", "-out", f"{name}.pem", "-startdate", "20200101000000Z", "-enddate",
                      "20200102000000Z", "-notext")
        else:
            self.ossl("x509", "-req", "-in", f"{name}.csr", "-CA", "ca1.pem", "-CAkey", "ca1.key", "-CAcreateserial",
                      "-days", "2", "-copy_extensions", "copyall", "-out", f"{name}.pem")


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
class VerifiedTlsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        missing = _prerequisites()
        if missing:
            if REQUIRED:
                raise RuntimeError(f"CA_PG_REQUIRE=1 but TLS test prerequisites are missing: {missing}")
            raise unittest.SkipTest(f"TLS test prerequisites missing: {missing}")
        print("\nTR-01 record: " + _run(["openssl", "version", "-a"]).stdout.splitlines()[0]
              + f" at {shutil.which('openssl')}")
        cls.tmp = tempfile.mkdtemp(prefix="ca-ms04-tls-")
        os.chmod(cls.tmp, 0o700)
        certs = Path(cls.tmp) / "certs"
        certs.mkdir(mode=0o700)
        Pki(certs)
        (certs / "pg_hba.conf").write_text(HBA, encoding="ascii")
        (certs / "postgresql.conf").write_text(SERVER_CONF, encoding="ascii")
        cls.admin_password = secrets.token_urlsafe(24)
        pw = certs / "admin_password"
        pw.write_text(cls.admin_password, encoding="ascii")
        os.chmod(pw, 0o600)
        cls.certs = certs
        uid, gid = os.getuid(), os.getgid()
        cls.name = f"ca-ms04-tls-{uuid.uuid4().hex[:10]}"
        tmpfs = lambda path, mode, size: ["--tmpfs", f"{path}:uid={uid},gid={gid},mode={mode},size={size}"]  # noqa: E731
        _run(["docker", "run", "-d", "--name", cls.name, "--user", f"{uid}:{gid}", "--read-only",
              *tmpfs("/var/lib/postgresql", "0700", "1g"), *tmpfs("/var/run/postgresql", "0775", "16m"),
              *tmpfs("/tmp", "1777", "64m"), "--cap-drop", "ALL", "--security-opt", "no-new-privileges:true",
              "--pids-limit", "256", "--memory", "1g", "-v", f"{certs}:/certs:ro", "-p", "127.0.0.1::5432",
              "-e", f"POSTGRES_USER={ADMIN}", "-e", "POSTGRES_PASSWORD_FILE=/certs/admin_password",
              "-e", f"POSTGRES_DB={DATABASE}", "-e", "POSTGRES_HOST_AUTH_METHOD=scram-sha-256",
              "-e", "POSTGRES_INITDB_ARGS=--auth-local=scram-sha-256 --auth-host=scram-sha-256",
              _image(), "postgres", "-c", "config_file=/certs/postgresql.conf"])
        try:
            port = _run(["docker", "port", cls.name, "5432/tcp"]).stdout.splitlines()[0].strip().rsplit(":", 1)[1]
            cls.port = int(port)
            cls.admin = cls.wait_ready()
        except BaseException:
            cls.cleanup()
            raise

    @classmethod
    def wait_ready(cls):
        deadline = time.monotonic() + 90
        while True:
            try:
                return cls.connect(ADMIN, cls.admin_password)
            except DbError:
                if time.monotonic() > deadline:
                    raise
                time.sleep(1)

    @classmethod
    def connect(cls, user, password, ca="ca1.pem", host="127.0.0.1", minimum="TLSv1.3", database=DATABASE):
        return Database(Endpoint(host, cls.port, database), user, password, timeout=10,
                        ssl_context=tls.verified_context(cls.certs / ca, minimum))

    @classmethod
    def cleanup(cls):
        subprocess.run(["docker", "rm", "-f", "-v", cls.name], capture_output=True, timeout=120)
        shutil.rmtree(cls.tmp, ignore_errors=True)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.admin.close()
        finally:
            cls.cleanup()

    def server(self, **settings):
        for key, value in settings.items():
            self.admin.run(f"ALTER SYSTEM SET {key} = '{value}'")
        self.admin.run("SELECT pg_reload_conf()")
        time.sleep(1.0)
        applied = {k: self.admin.one(f"SELECT current_setting('{k}')")[0] for k in settings}
        self.assertEqual(applied, settings)  # the case is really in effect on the server

    def restore(self):
        self.admin.run("ALTER SYSTEM RESET ALL")
        self.admin.run("SELECT pg_reload_conf()")
        time.sleep(1.0)
        self.assert_connects()  # positive control: the refusal came from the case

    def assert_connects(self, **kwargs):
        db = self.connect(ADMIN, self.admin_password, **kwargs)
        try:
            return tls.require_tls(db, kwargs.get("minimum", tls.DEFAULT_MINIMUM))
        finally:
            db.close()

    def assert_refused(self, expected_type, **kwargs):
        with self.assertRaises(DbError) as ctx:
            self.connect(ADMIN, self.admin_password, **kwargs).close()
        self.assertEqual(ctx.exception.sqlstate, "08000")
        self.assertIn(expected_type, str(ctx.exception))
        self.assertNotIn(self.admin_password, str(ctx.exception))

    def test_1_verified_tls_on_loopback_by_address_and_name(self):
        self.assertEqual(self.assert_connects(), "TLSv1.3")
        self.assertEqual(self.assert_connects(host="localhost"), "TLSv1.3")
        on, version, cipher = tls.session_tls(self.admin)
        print(f"\nAT-08b secure mode observation: session ssl={on}, version={version}, cipher={cipher}")
        self.assertEqual((on, version), (True, "TLSv1.3"))

    def test_2_secure_mode_process_role_connects_only_with_verified_tls(self):
        password = secrets.token_urlsafe(24)
        self.admin.run(f"CREATE ROLE ca_worker LOGIN NOSUPERUSER NOBYPASSRLS PASSWORD '{password}'")
        own = Path(self.tmp) / "worker-secrets"
        own.mkdir(mode=0o700)
        (own / "ca_worker.password").write_text(password, encoding="ascii")
        os.chmod(own / "ca_worker.password", 0o600)
        environ = {"CA_SECURITY_MODE": "secure", "CA_PG_SECRET_DIR": str(own), "CA_PLATFORM_DATABASE": DATABASE,
                   "CA_PG_HOST": "127.0.0.1", "CA_PG_PORT": str(self.port),
                   "CA_PG_SSL_ROOT_CERT": str(self.certs / "ca1.pem")}
        db = roles.connector("worker", environ)()
        try:
            self.assertEqual(tls.session_tls(db)[:2], (True, "TLSv1.3"))
        finally:
            db.close()
        with self.assertRaises(DbError):
            roles.connector("worker", {**environ, "CA_PG_SSL_ROOT_CERT": str(self.certs / "ca2.pem")})()

    def test_3_wrong_ca_is_refused(self):
        self.assert_refused("SSLCertVerificationError", ca="ca2.pem")
        self.assert_connects()

    def test_4_wrong_hostname_is_refused(self):
        self.server(ssl_cert_file="/certs/wronghost.pem", ssl_key_file="/certs/wronghost.key")
        try:
            self.assert_refused("SSLCertVerificationError")
            self.assert_refused("SSLCertVerificationError", host="localhost")
        finally:
            self.restore()

    def test_5_expired_certificate_is_refused(self):
        self.server(ssl_cert_file="/certs/expired.pem", ssl_key_file="/certs/expired.key")
        try:
            self.assert_refused("SSLCertVerificationError")
        finally:
            self.restore()

    def test_6_downgrade_below_the_client_minimum_is_refused(self):
        self.server(ssl_max_protocol_version="TLSv1.2")
        try:
            self.assert_refused("SSL")
            self.assertEqual(self.assert_connects(minimum="TLSv1.2"), "TLSv1.2")  # the protocol is the cause
        finally:
            self.restore()

    def test_7_server_without_tls_is_refused_without_plaintext_fallback(self):
        self.server(ssl="off")
        try:
            self.assert_refused("InterfaceError")
            # The server side also refuses plaintext TCP (hostssl only): a development-mode client is turned away.
            with self.assertRaises(DbError) as ctx:
                Database(Endpoint("127.0.0.1", self.port, DATABASE), ADMIN, self.admin_password, timeout=10)
            self.assertEqual(ctx.exception.sqlstate, "28000")
        finally:
            self.restore()


if __name__ == "__main__":
    unittest.main()
