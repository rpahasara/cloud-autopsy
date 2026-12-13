"""CA-MS-04 P1, P2 and P5, offline parts (no database).

AT-02 no session-level tenant setting in the source; AT-06 a process role that can see a migration credential
refuses to start (secure mode); AT-29 credential-file checks on the opened objects (POSIX); AT-30 the closed
error-code registry refuses an unknown code or an inconsistent retry flag before any statement; AT-31 secure
mode refuses the unsupported-platform escape hatch; the verified TLS context; migration 0011 byte pin.
The PostgreSQL parts are in tests/integration/test_ca_ms04_db.py and test_ca_ms04_tls_db.py.
"""

import hashlib
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.app import platform_worker, roles  # noqa: E402
from cloud_autopsy.core import errors as E  # noqa: E402
from cloud_autopsy.core.protocol import GAP_REASONS  # noqa: E402
from cloud_autopsy.db import credentials, queue  # noqa: E402
from cloud_autopsy.worker import runtime as RT  # noqa: E402

POSIX = os.name == "posix"
TENANT = "a1111111-1111-4111-8111-11111111111a"
SECRET = "Synthetic-Cred-0123456789abcdef"


class RecordingDb:
    """Records every statement; any statement at all fails the AT-30 tests (refusal must come first)."""

    def __init__(self):
        self.statements = []

    def run(self, sql, **params):
        self.statements.append(sql)
        raise AssertionError("no statement may run")

    one = run


def job():
    return queue.ClaimedJob(TENANT, "c3333333-3333-4333-8333-33333333333c", "adapter.acquire",
                            "d4444444-4444-4444-8444-44444444444d", {}, 1, 5, "e5555555-5555-4555-8555-55555555555e")


class ErrorCodeRegistryTests(unittest.TestCase):  # AT-30, QUEUE-01
    def test_unregistered_code_is_refused_before_any_statement(self):
        db = RecordingDb()
        with self.assertRaisesRegex(queue.QueueError, "not registered"):
            queue.fail(db, job(), "made_up_code")
        self.assertEqual(db.statements, [])

    def test_retry_flag_must_match_the_code_class(self):
        for code, retryable in (("payload_digest_mismatch", True), (E.RESULT_INVALID, True), ("output_limit", True),
                                ("timeout", False), ("synthetic_error", False)):
            db = RecordingDb()
            with self.subTest(code=code, retryable=retryable):
                with self.assertRaisesRegex(queue.QueueError, "contradicts"):
                    queue.fail(db, job(), code, retryable=retryable)
                self.assertEqual(db.statements, [])

    def test_malformed_code_is_still_refused(self):
        with self.assertRaisesRegex(queue.QueueError, "malformed"):
            queue.fail(RecordingDb(), job(), "Bad Code")

    def test_registry_covers_every_code_the_worker_can_report(self):
        for failure in RT.FAILURE_GAPS:
            if failure != "rejected":  # reported by its contract code, all of which are registered
                self.assertIn(failure, queue.ERROR_CODES)
                self.assertEqual(queue.ERROR_CODES[failure] == queue.RETRYABLE,
                                 failure in platform_worker.RETRYABLE_RUNTIME_FAILURES, failure)
        for code in E.ALL_CODES:
            self.assertEqual(queue.ERROR_CODES[code], queue.FINAL)
        for reason in GAP_REASONS:
            self.assertEqual(queue.ERROR_CODES["acquisition_" + reason], queue.RETRYABLE)
        for code in queue.ERROR_CODES:
            self.assertTrue(queue.ERROR_CODE.fullmatch(code), code)
        self.assertFalse(set(queue.SYSTEM_ERROR_CODES) & set(queue.ERROR_CODES))


class StaticTenantSettingTests(unittest.TestCase):  # AT-02, RLS-02
    SESSION_SET = re.compile(r"SET\s+(?!LOCAL\b)(SESSION\s+)?ca\.tenant_id|set_config\(\s*'ca\.tenant_id'[^)]*false",
                             re.IGNORECASE)

    def test_no_session_level_tenant_setting_in_product_source(self):
        hits = []
        for path in sorted((REPO / "src").rglob("*")):
            if path.suffix in (".py", ".sql") and path.is_file():
                text = path.read_text(encoding="utf-8")
                hits += [f"{path.relative_to(REPO)}: {m.group(0)}" for m in self.SESSION_SET.finditer(text)]
        self.assertEqual(hits, [])

    def test_the_static_check_detects_a_planted_session_setting(self):
        self.assertTrue(self.SESSION_SET.search("db.run(\"SET ca.tenant_id = 'x'\")"))
        self.assertTrue(self.SESSION_SET.search("SELECT set_config('ca.tenant_id', :t, false)"))
        self.assertFalse(self.SESSION_SET.search("SELECT set_config('ca.tenant_id', :t, true)"))
        self.assertFalse(self.SESSION_SET.search("SET LOCAL ca.tenant_id = 'x'"))


@unittest.skipUnless(POSIX, "secure credential loading is POSIX only; refused elsewhere (tested below)")
class CredentialFileTests(unittest.TestCase):  # AT-29, CRED-02
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ca-cred-")
        self.dir = os.path.join(self.tmp, "secrets")
        os.mkdir(self.dir, 0o700)
        self.write("ca_worker.password", SECRET + "\n")

    def tearDown(self):
        for root, dirs, files in os.walk(self.tmp, topdown=False):
            for n in files + dirs:
                p = os.path.join(root, n)
                if not os.path.islink(p) and os.path.isdir(p):
                    os.chmod(p, 0o700)
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text, mode=0o600, directory=None):
        path = os.path.join(directory or self.dir, name)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, mode)
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(text)
        os.chmod(path, mode)
        return path

    def refused(self, check, directory=None, name="ca_worker.password", **kwargs):
        with self.assertRaises(credentials.CredentialError) as ctx:
            credentials.read_secret(directory or self.dir, name, **kwargs)
        self.assertEqual(ctx.exception.check, check)
        self.assertNotIn(SECRET, str(ctx.exception))

    def test_a_private_regular_file_is_read(self):
        self.assertEqual(credentials.read_secret(self.dir, "ca_worker.password"), SECRET)

    def test_symlinked_file_is_refused(self):
        target = self.write("real", SECRET)
        os.symlink(target, os.path.join(self.dir, "linked.password"))
        self.refused("file_symlink", name="linked.password")

    def test_symlinked_directory_is_refused(self):
        link = os.path.join(self.tmp, "dirlink")
        os.symlink(self.dir, link)
        self.refused("directory_symlink", directory=link)

    def test_group_or_world_readable_file_is_refused(self):
        for mode in (0o640, 0o604, 0o644):
            with self.subTest(mode=oct(mode)):
                os.chmod(os.path.join(self.dir, "ca_worker.password"), mode)
                self.refused("file_permissions")

    def test_group_or_world_accessible_directory_is_refused(self):
        os.chmod(self.dir, 0o750)
        self.refused("directory_permissions")

    def test_wrong_owner_is_refused(self):
        # Changing ownership needs privileges the test does not use; the owner check compares the opened
        # objects' st_uid with the expected user, so an unexpected expected user exercises the same check.
        self.refused("directory_owner", expected_uid=os.geteuid() + 1)

    def test_extra_hard_link_is_refused(self):
        os.link(os.path.join(self.dir, "ca_worker.password"), os.path.join(self.tmp, "copy"))
        self.refused("file_hard_links")

    def test_oversized_file_is_refused(self):
        self.write("big.password", "a" * 5000)
        self.refused("file_too_large", name="big.password")

    def test_invalid_content_is_refused(self):
        for text in ("", "\n", "has space", "tab\there", "café".encode("utf-8").decode("latin-1")):
            with self.subTest(text=repr(text)):
                path = os.path.join(self.dir, "bad.password")
                with open(path, "w", encoding="latin-1") as fh:
                    fh.write(text)
                os.chmod(path, 0o600)
                self.refused("content_invalid", name="bad.password")

    def test_fifo_and_directory_are_refused_without_blocking(self):
        os.mkfifo(os.path.join(self.dir, "fifo.password"), 0o600)
        self.refused("file_not_regular", name="fifo.password")
        os.mkdir(os.path.join(self.dir, "sub.password"), 0o700)
        self.refused("file_not_regular", name="sub.password")

    def test_missing_file_and_path_names_are_refused(self):
        self.refused("file_missing", name="absent.password")
        self.refused("name", name="../ca_worker.password")


@unittest.skipIf(POSIX, "the refusal off POSIX is tested only where it applies")
class CredentialPlatformTests(unittest.TestCase):
    def test_secure_loading_is_refused_off_posix(self):
        with self.assertRaises(credentials.CredentialError) as ctx:
            credentials.read_secret(tempfile.gettempdir(), "x.password")
        self.assertEqual(ctx.exception.check, "platform")


class SecureModeConfigTests(unittest.TestCase):  # AT-06, AT-31
    def environ(self, secret_dir, **extra):
        return {"CA_SECURITY_MODE": "secure", "CA_PG_SECRET_DIR": secret_dir, "CA_PLATFORM_DATABASE": "x",
                "CA_PG_SSL_ROOT_CERT": "/nonexistent/ca.pem", **extra}

    def test_air003_tls02_secure_mode_without_a_trusted_ca_fails_before_any_connection(self):
        env = self.environ("/unused")
        del env["CA_PG_SSL_ROOT_CERT"]
        settings = (("127.0.0.1", 55432, "x"), "ca_worker", "synthetic-password")
        with mock.patch.object(roles, "database_settings", return_value=settings), \
                mock.patch.object(roles, "_adapter", side_effect=AssertionError("a connection was attempted")):
            with self.assertRaisesRegex(roles.ConfigError, "TLS"):
                roles.connector("worker", env)
            env["CA_PG_SSL_ROOT_CERT"] = ""
            with self.assertRaisesRegex(roles.ConfigError, "TLS"):
                roles.connector("worker", env)

    def test_air003_tls02_development_mode_is_never_selected_silently_for_a_remote_database(self):
        for env in ({"CA_PG_HOST": "db.synthetic.example"}, {"CA_PG_HOST": "10.0.0.5"},
                    {"CA_PG_HOST": "db.synthetic.example", "CA_SECURITY_MODE": "development"}):
            with self.subTest(env=env):
                with tempfile.TemporaryDirectory() as d:
                    (Path(d) / "ca_worker.password").write_text("synthetic", encoding="ascii")
                    with self.assertRaisesRegex(roles.ConfigError, "development mode"):
                        roles.database_settings("worker", dict(env, CA_PG_SECRET_DIR=d, CA_PLATFORM_DATABASE="x"))

    def test_air003_tls02_development_mode_keeps_loopback_and_local_sockets(self):  # historical compatibility
        for host in (None, "127.0.0.1", "::1", "localhost", "/var/run/postgresql"):
            with self.subTest(host=host):
                with tempfile.TemporaryDirectory() as d:
                    (Path(d) / "ca_worker.password").write_text("synthetic", encoding="ascii")
                    env = {"CA_PG_SECRET_DIR": d, "CA_PLATFORM_DATABASE": "x"}
                    if host:
                        env["CA_PG_HOST"] = host
                    self.assertEqual(roles.database_settings("worker", env)[0][0], host or "127.0.0.1")

    def test_unknown_mode_is_a_configuration_error(self):
        with self.assertRaises(roles.ConfigError):
            roles.security_mode({"CA_SECURITY_MODE": "relaxed"})
        self.assertEqual(roles.security_mode({}), roles.DEVELOPMENT)

    def test_migration_credential_directory_in_environment_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaisesRegex(roles.ConfigError, "migration credential"):
                roles.database_settings("worker", self.environ(d, CA_PG_MIGRATION_SECRET_DIR="/elsewhere"))

    def test_readable_migrator_password_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("ca_worker.password", "ca_migrator.password"):
                Path(d, name).write_text("x", encoding="ascii")
            with self.assertRaisesRegex(roles.ConfigError, "migrator credential is readable"):
                roles.database_settings("worker", self.environ(d))

    def test_other_roles_credentials_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("ca_worker.password", "ca_relay.password"):
                Path(d, name).write_text("x", encoding="ascii")
            with self.assertRaisesRegex(roles.ConfigError, "only this role's credential"):
                roles.database_settings("worker", self.environ(d))

    @unittest.skipUnless(POSIX, "secure credential loading is POSIX only")
    def test_own_private_credential_is_accepted_and_tls_is_required(self):
        with tempfile.TemporaryDirectory() as d:
            os.chmod(d, 0o700)
            path = Path(d, "ca_worker.password")
            path.write_text(SECRET, encoding="ascii")
            os.chmod(path, 0o600)
            _, user, password = roles.database_settings("worker", self.environ(d))
            self.assertEqual((user, password), ("ca_worker", SECRET))
            with self.assertRaisesRegex(roles.ConfigError, "TLS configuration"):
                roles.connector("worker", self.environ(d))  # the CA file does not exist: no connection attempt

    def test_secure_mode_refuses_the_unsupported_platform_escape_hatch(self):  # AT-31
        args = SimpleNamespace(tenant=[TENANT], lease_seconds=30, adapter_entry="synthetic-k8s",
                               worker_id="worker-1", allow_unsupported_platform=True)
        with self.assertRaisesRegex(roles.ConfigError, "refuses --allow-unsupported-platform"):
            roles.run_worker(args, {"CA_SECURITY_MODE": "secure"}, None, None)


# A synthetic public CA certificate (generated for this test; its private key was discarded, never kept).
SYNTHETIC_CA_PEM = """\
-----BEGIN CERTIFICATE-----
MIIBpjCCAU2gAwIBAgIUBBwUYogpnAF3RArG9bP/WsVqF70wCgYIKoZIzj0EAwIw
KTEnMCUGA1UEAwweY2EtbXMwNC1zeW50aGV0aWMtdW5pdC10ZXN0LWNhMB4XDTI2
MTIxMDEzNTkxOVoXDTM2MTIwNzEzNTkxOVowKTEnMCUGA1UEAwweY2EtbXMwNC1z
eW50aGV0aWMtdW5pdC10ZXN0LWNhMFkwEwYHKoZIzj0CAQYIKoZIzj0DAQcDQgAE
3li3Qz614cE7YNWdAHqGugx74tzzv7RD/f/vtqySh3IDWJL8YWOtmyqgpnvMbzC0
R9TLolaZi51WHwn4ZSzv0aNTMFEwHQYDVR0OBBYEFLCXUY+bNN31mCTlBvmp3ovX
BJv1MB8GA1UdIwQYMBaAFLCXUY+bNN31mCTlBvmp3ovXBJv1MA8GA1UdEwEB/wQF
MAMBAf8wCgYIKoZIzj0EAwIDRwAwRAIgTHyAOzdgUttnM0ozs0myUjt+BC5yQbJ6
T2RFnfJ1HrgCIDaIySHKDVPjitfCVGkUNZLU1gtpHEQbr30qzUfKAidM
-----END CERTIFICATE-----
"""


class TlsContextTests(unittest.TestCase):  # P2 (context properties; connections are tested on PostgreSQL)
    def test_context_requires_verification_hostname_and_minimum(self):
        import ssl
        from cloud_autopsy.db import tls
        with tempfile.TemporaryDirectory() as d:
            pem = Path(d, "ca.pem")
            pem.write_text(SYNTHETIC_CA_PEM, encoding="ascii")
            ctx = tls.verified_context(pem)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.minimum_version, ssl.TLSVersion.TLSv1_3)
        self.assertEqual(len(ctx.get_ca_certs()), 1)  # only the configured CA: no system trust store

    def test_missing_ca_and_unknown_minimum_are_refused(self):
        from cloud_autopsy.db import tls
        with self.assertRaises(tls.TlsConfigError):
            tls.verified_context(None)
        with self.assertRaises(tls.TlsConfigError):
            tls.verified_context("/nonexistent/ca.pem")
        with self.assertRaises(tls.TlsConfigError):
            tls.verified_context("/nonexistent/ca.pem", minimum="TLSv1.1")


class MigrationPinTests(unittest.TestCase):
    def test_migration_0011_is_byte_identical(self):
        data = (REPO / "src" / "cloud_autopsy" / "db" / "migrations" / "0011_platform_tenancy_queue.sql").read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         "2aba5f053b7e6e61147650ea510cfe32c4acce3307afe47bc2efb141b64a2f18")

