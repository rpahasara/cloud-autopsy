"""CA4-GPT-006 (AI-assisted review of 31b55ad): runtime credential isolation. Synthetic credentials only.

Directory separation is not OS-enforced separation. With every process role running under one OS user, each
role's credential directory is private (0700, owned by that user), so every role's process can still open
every other role's credential, the migrator's included. The secure operating configuration therefore needs
one OS identity per process role, and secure mode must refuse a layout in which another role's credential is
readable by the starting process.

* ``SameIdentityTests`` (unprivileged, every POSIX host): the shared-identity layout is shown to be readable
  across roles, and secure mode must refuse it.
* ``DistinctIdentityTests`` (privileged; runs only with ``CA_PRIVILEGED_TESTS=1`` in a disposable environment
  with passwordless sudo, and is otherwise SKIPPED, never reported as passing): three disposable OS users,
  one per role; the worker's process loads its own credential and cannot open the relay's or the migrator's.
"""

import json
import os
import secrets
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
if str(REPO / "src") not in sys.path:
    sys.path.insert(0, str(REPO / "src"))

from cloud_autopsy.app import roles  # noqa: E402

POSIX = os.name == "posix" and hasattr(os, "O_NOFOLLOW")
PRIVILEGED = os.environ.get("CA_PRIVILEGED_TESTS") == "1"
ROLES = ("ca_worker", "ca_relay", "ca_migrator")


def layout(root, owner=None):
    """root/<role>/<role>.password, private (0700 / 0600); synthetic random values."""
    for role in ROLES:
        own = Path(root) / role
        own.mkdir(mode=0o700)
        path = own / f"{role}.password"
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w", encoding="ascii") as fh:
            fh.write(secrets.token_urlsafe(24))
    return {role: str(Path(root) / role) for role in ROLES}


def secure_environment(secret_dir):
    return {"CA_SECURITY_MODE": "secure", "CA_PG_SECRET_DIR": secret_dir, "CA_PLATFORM_DATABASE": "ca_synthetic"}


@unittest.skipUnless(POSIX, "secure credential loading is POSIX only")
class SameIdentityTests(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="ca-gpt006-")
        os.chmod(self.root, 0o700)
        self.addCleanup(shutil.rmtree, self.root)
        self.dirs = layout(self.root)

    def test_directory_separation_alone_does_not_stop_a_same_identity_read(self):
        # The fact under review: one OS user, per-role directories; the worker's process opens the others.
        for role in ("ca_relay", "ca_migrator"):
            fd = os.open(os.path.join(self.dirs[role], f"{role}.password"), os.O_RDONLY)
            os.close(fd)

    def test_secure_mode_refuses_when_another_roles_credential_is_readable(self):
        with self.assertRaises(roles.ConfigError) as caught:
            roles.database_settings("worker", secure_environment(self.dirs["ca_worker"]))
        self.assertIn("not separated by OS identity", str(caught.exception))
        self.assertNotIn(self.root, str(caught.exception))  # no path or value in the message


def _sudo_available():
    if not (POSIX and PRIVILEGED and shutil.which("sudo")):
        return False
    return subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0


CHILD = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
from cloud_autopsy.app import roles
env = json.loads(sys.argv[2])
report = {"uid": os.geteuid()}
try:
    roles.database_settings("worker", env)
    report["own"] = "loaded"
except roles.ConfigError as exc:
    report["own"] = "refused: " + str(exc)
for name, path in json.loads(sys.argv[3]).items():
    try:
        os.close(os.open(path, os.O_RDONLY))
        report[name] = "readable"
    except OSError as exc:
        report[name] = "denied:" + (os.strerror(exc.errno) if exc.errno else type(exc).__name__)
print(json.dumps(report, sort_keys=True))
"""


@unittest.skipUnless(_sudo_available(), "privileged OS-identity test: needs CA_PRIVILEGED_TESTS=1 and passwordless "
                                        "sudo in a disposable environment (NOT verified here)")
class DistinctIdentityTests(unittest.TestCase):
    """Intended operating configuration: one OS user per process role; a root-owned credential root (0711)
    holding one directory per role, owned by that role's user (0700), each with its own credential (0600)."""

    USERS = {"ca_worker": "ca-osid-worker", "ca_relay": "ca-osid-relay", "ca_migrator": "ca-osid-migrator"}

    @classmethod
    def setUpClass(cls):
        def sudo(*argv):
            subprocess.run(["sudo", "-n", *argv], check=True, capture_output=True)
        cls.sudo = staticmethod(sudo)
        for user in cls.USERS.values():
            sudo("useradd", "--system", "--no-create-home", "--shell", "/usr/sbin/nologin", user)
        cls.base = tempfile.mkdtemp(prefix="ca-gpt006-osid-")
        os.chmod(cls.base, 0o755)
        cls.src = os.path.join(cls.base, "src")
        shutil.copytree(REPO / "src", cls.src, ignore=shutil.ignore_patterns("__pycache__"))
        cls.root = os.path.join(cls.base, "credentials")
        os.mkdir(cls.root, 0o700)
        cls.dirs = layout(cls.root)
        for role, user in cls.USERS.items():
            sudo("chown", "-R", f"{user}:{user}", cls.dirs[role])
        sudo("chown", "root:root", cls.root)
        sudo("chmod", "0711", cls.root)  # traversable, not listable

    @classmethod
    def tearDownClass(cls):
        cls.sudo("rm", "-rf", cls.base)
        for user in cls.USERS.values():
            subprocess.run(["sudo", "-n", "userdel", user], capture_output=True)

    def run_as(self, user, secret_dir, others):
        done = subprocess.run(["sudo", "-n", "-u", user, sys.executable, "-I", "-c", CHILD, self.src,
                               json.dumps(secure_environment(secret_dir)), json.dumps(others)],
                              capture_output=True, timeout=60, cwd="/")
        self.assertEqual(done.returncode, 0, done.stderr.decode("utf-8", "replace")[-400:])
        return json.loads(done.stdout)

    def test_the_worker_identity_loads_its_own_credential_and_cannot_open_another_roles(self):
        others = {role: os.path.join(self.dirs[role], f"{role}.password") for role in ("ca_relay", "ca_migrator")}
        report = self.run_as(self.USERS["ca_worker"], self.dirs["ca_worker"], others)
        print(f"\nCA4-GPT-006 distinct-identity observation: {report}", file=sys.stderr)
        self.assertEqual(report["own"], "loaded")
        self.assertEqual(report["ca_relay"], "denied:Permission denied")
        self.assertEqual(report["ca_migrator"], "denied:Permission denied")

    def test_the_relay_identity_cannot_use_the_worker_directory(self):
        report = self.run_as(self.USERS["ca_relay"], self.dirs["ca_worker"], {})
        self.assertTrue(report["own"].startswith("refused:"), report)


if __name__ == "__main__":
    unittest.main()
