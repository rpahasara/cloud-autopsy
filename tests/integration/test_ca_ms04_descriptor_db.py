"""CA-MS-04 AT-14: no descriptor of the worker reaches an adapter while the worker holds a real, open
database connection (disposable synthetic PostgreSQL). Run without isolation (the CA-MS-03 descriptor
policy, close_fds) and, where the host provides its prerequisites, through the isolation launcher."""

import json
import os
import stat
import unittest

import _db

from cloud_autopsy.worker import isolation as ISO
from cloud_autopsy.worker import runtime as RT

CONTAIN = RT.APPROVED_ENTRY_POINTS["synthetic-probe-contain"]


@unittest.skipUnless(_db.AVAILABLE, _db.SKIP_REASON)
@unittest.skipUnless(os.name == "posix", "POSIX only")
class DescriptorIsolationWithLiveDatabaseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fx = _db.Fixture()
        cls.worker = cls.fx.connect("ca_worker")

    @classmethod
    def tearDownClass(cls):
        cls.fx.close()

    def worker_sockets(self):
        found = []
        for name in os.listdir("/proc/self/fd"):
            try:
                if stat.S_ISSOCK(os.fstat(int(name)).st_mode):
                    found.append(int(name))
            except OSError:
                pass
        return found

    def run_probe(self, isolation):
        self.assertEqual(self.worker.one("SELECT 1")[0], 1)  # the connection is live during the run
        outcome = RT.run_process(CONTAIN, b"{}", timeout_ms=15000, max_output_bytes=65536, isolation=isolation)
        self.assertEqual((outcome.status, outcome.exit_code), ("exited", 0), outcome)
        self.assertEqual(self.worker.one("SELECT 1")[0], 1)
        return json.loads(outcome.stdout)

    def test_at14_without_isolation(self):
        self.assertTrue(self.worker_sockets(), "positive control: the worker holds a socket")
        report = self.run_probe(None)
        self.assertEqual(report["socket_fds"], [])

    @unittest.skipUnless(ISO.check().get("available"), "isolation prerequisites missing (NOT verified here)")
    def test_at14_through_the_isolation_launcher(self):
        report = self.run_probe(ISO.DEFAULT_POLICY)
        self.assertEqual(report["socket_fds"], [])
        self.assertTrue(set(report["fds"]) <= {0, 1, 2}, report["fds"])
        self.assertTrue(report["isolation"].startswith("nnp,seccomp,landlock"))


if __name__ == "__main__":
    unittest.main()
