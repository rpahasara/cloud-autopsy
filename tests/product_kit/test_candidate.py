"""Candidate isolation and verification against a synthetic candidate Git checkout (real process boundary).

INTERNAL VALIDATION — EXAMPLE, NOT HELD OUT. The synthetic checkout only has the candidate's shape; the real pinned
candidate is checked in test_real_candidate.py.
"""

import os
import unittest

from pk_fixtures import REPO, KitError, db_site, git, stub_candidate, tmpdir  # sets the kit import path

import pk_candidate as C  # noqa: E402  (after pk_fixtures)

REQUIRE_CLEAN = os.environ.get("CA_KIT_REQUIRE_CLEAN") == "1"


def problems_of(exc):
    return str(exc).split("candidate verification failed: ", 1)[-1].split("; ")


class Verifier(unittest.TestCase):
    def setUp(self):
        self.root, self.manifest = stub_candidate(self)

    def verify(self, manifest=None, site=None):
        import sys
        return C.verify_candidate(self.root, REPO, manifest or self.manifest, sys.executable, site)

    def assert_problem(self, needle, **kw):
        with self.assertRaises(KitError) as cm:
            self.verify(**kw)
        self.assertTrue(any(needle in p for p in problems_of(cm.exception)), str(cm.exception))

    def test_clean_candidate_verifies(self):
        try:
            report = self.verify(site=db_site(self))
        except KitError as exc:
            others = [p for p in problems_of(exc) if "toolkit checkout is not clean" not in p]
            if others or REQUIRE_CLEAN:
                raise
            self.skipTest("toolkit checkout has uncommitted changes (CI runs this with CA_KIT_REQUIRE_CLEAN=1)")
        self.assertEqual(report["candidate_commit"], self.manifest["candidate_commit"])
        self.assertIn("process flags -I -S -B", report["checks"])
        self.assertIn("database driver tree (versions, RECORD hashes, no extra files)", report["checks"])
        self.assertIn("interpreter and stdlib digests", report["checks"])

    def test_wrong_sha(self):
        self.assert_problem("not the pinned", manifest=dict(self.manifest, candidate_commit="0" * 40))

    def test_dirty_tracked_file(self):
        (self.root / "tools" / "collect_k8s.py").write_text("print('changed')\n", encoding="utf-8")
        self.assert_problem("not clean")

    def test_untracked_file(self):
        (self.root / "src" / "cloud_autopsy" / "extra.py").write_text("", encoding="utf-8")
        self.assert_problem("not clean")

    def test_ignored_file_counts_as_dirty(self):
        (self.root / "local").mkdir()
        (self.root / "local" / "override.py").write_text("", encoding="utf-8")
        self.assert_problem("not clean")

    def test_modified_migration_even_when_committed(self):
        (self.root / "src/cloud_autopsy/db/migrations/0002_more.sql").write_text("-- edited\n", encoding="utf-8")
        git(self.root, "commit", "-q", "-am", "edit a migration")
        self.assert_problem("migration hashes differ")
        self.assert_problem("not the pinned")

    def test_modified_pinned_file(self):
        (self.root / "deploy/kind/rbac-incident.yaml").write_text("kind: ClusterRole\n", encoding="utf-8")
        git(self.root, "commit", "-q", "-am", "widen rbac")
        self.assert_problem("rbac-incident.yaml: differs")

    def test_image_digest_mismatch(self):
        bad = dict(self.manifest, images=dict(self.manifest["images"], workload="x/y:1@sha256:" + "f" * 64))
        self.assert_problem("workload image digest differs", manifest=bad)

    def test_profile_and_version_mismatch(self):
        bad = dict(self.manifest, versions=dict(self.manifest["versions"], rule_profile=2))
        self.assert_problem("versions", manifest=bad)

    def test_dependency_mismatch(self):
        self.assert_problem("differs from requirements-db.txt", site=db_site(self, version="3.2.8"))

    def test_tampered_dependency_file_detected(self):
        site = db_site(self)
        (site / "psycopg" / "__init__.py").write_bytes(b"import os  # replaced\n")
        self.assert_problem("differs from its RECORD hash", site=site)

    def test_unrecorded_dependency_file_detected(self):
        site = db_site(self)
        (site / "sitecustomize.py").write_text("print('planted')\n", encoding="utf-8")
        self.assert_problem("not installed by any pinned distribution", site=site)

    def test_record_path_escape_detected(self):
        site = db_site(self)
        rec = next(site.glob("*.dist-info/RECORD"))
        rec.write_text(rec.read_text(encoding="utf-8") + "../outside.py,sha256=x,1\n", encoding="utf-8")
        self.assert_problem("escapes the driver tree", site=site)

    def test_report_pins_interpreter_stdlib_and_driver_tree(self):
        import sys
        try:
            report = self.verify(site=db_site(self))
        except KitError as exc:
            if any("toolkit checkout is not clean" not in p for p in problems_of(exc)) or REQUIRE_CLEAN:
                raise
            self.skipTest("toolkit checkout has uncommitted changes")
        integ = report["integrity"]
        self.assertEqual(integ["interpreter_sha256"], __import__("hashlib").sha256(
            open(sys.executable, "rb").read()).hexdigest())
        self.assertGreater(integ["stdlib_files"], 100)
        self.assertEqual(len(integ["db_site_sha256"]), 64)
        self.assertEqual(C.drift(report, report), [])
        moved = dict(report, integrity=dict(integ, stdlib_sha256="0" * 64))
        self.assertEqual(C.drift(report, moved), ["integrity"])

    def test_local_dependency_cannot_replace_the_engine(self):
        self.assert_problem("contains a cloud_autopsy package", site=db_site(self, extra=["cloud_autopsy"]))

    def test_db_site_inside_candidate_refused(self):
        inside = self.root / "local" / "site"
        (inside / "psycopg-3.2.9.dist-info").mkdir(parents=True)
        self.assert_problem("inside the candidate checkout", site=inside)

    def test_checkouts_must_be_separate(self):
        import sys
        with self.assertRaises(KitError) as cm:
            C.verify_candidate(REPO, REPO, self.manifest, sys.executable)
        self.assertIn("must be separate", str(cm.exception))


class Environment(unittest.TestCase):
    def test_environment_contamination_cannot_reach_the_candidate(self):
        """PYTHONPATH, PYTHONSTARTUP and a planted cloud_autopsy package are ignored by the isolated process."""
        import sys
        root, manifest = stub_candidate(self)
        evil = tmpdir(self)
        (evil / "cloud_autopsy").mkdir()
        (evil / "cloud_autopsy" / "__init__.py").write_text("raise SystemExit('planted')\n", encoding="utf-8")
        (evil / "sitecustomize.py").write_text("raise SystemExit('planted')\n", encoding="utf-8")
        saved = {k: os.environ.get(k) for k in ("PYTHONPATH", "PYTHONSTARTUP", "KUBECONFIG", "AWS_ACCESS_KEY_ID")}
        os.environ.update(PYTHONPATH=str(evil), PYTHONSTARTUP=str(evil / "sitecustomize.py"),
                          KUBECONFIG=str(evil / "kc"), AWS_ACCESS_KEY_ID="EXAMPLEONLY")
        try:
            probe = C.probe_candidate(sys.executable, root)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        self.assertEqual(C.check_probe(probe, root, manifest), [])
        self.assertFalse(any(k in probe["env_keys"] for k in ("PYTHONPATH", "KUBECONFIG", "AWS_ACCESS_KEY_ID")))
        self.assertTrue(all(str(root / "src") in m for m in probe["modules"]))

    def test_candidate_env_refuses_dangerous_variables(self):
        for k in ("PYTHONPATH", "PYTHONHOME", "KUBECONFIG", "AWS_SECRET_ACCESS_KEY", "GOOGLE_APPLICATION_CREDENTIALS"):
            with self.subTest(k=k), self.assertRaisesRegex(KitError, "may not be passed"):
                C.candidate_env({k: "x"})

    def test_check_probe_flags_every_escape(self):
        root, manifest = stub_candidate(self)
        import sys
        good = C.probe_candidate(sys.executable, root)
        cases = [
            (dict(good, flags=dict(good["flags"], isolated=0)), "isolated is off"),
            (dict(good, site_loaded=True), "site module"),
            (dict(good, sys_path=good["sys_path"] + [str(tmpdir(self) / "site-packages")]), "site-packages"),
            (dict(good, sys_path=good["sys_path"] + [str(tmpdir(self))]), "outside the candidate"),
            (dict(good, modules=[str(tmpdir(self) / "cloud_autopsy" / "__init__.py")]), "outside the candidate"),
            (dict(good, env_keys=good["env_keys"] + ["PYTHONPATH"]), "environment carries"),
            (dict(good, python="3.99"), "manifest pins"),
        ]
        for probe, needle in cases:
            with self.subTest(needle=needle):
                self.assertTrue(any(needle in p for p in C.check_probe(probe, root, manifest)), needle)

    def test_toolkit_status_allows_only_bytecode_caches(self):
        self.assertEqual(C.toolkit_status_problems(["!! tools/product_kit/__pycache__/"]), [])
        self.assertTrue(C.toolkit_status_problems(["!! local/override.py"]))
        self.assertTrue(C.toolkit_status_problems(["?? tools/product_kit/new.py"]))

    def test_toolkit_process_never_imports_the_engine(self):
        import sys
        self.assertNotIn("cloud_autopsy", sys.modules)
        self.assertEqual(C.toolkit_process_problems(tmpdir(self), REPO), [])

    def test_candidate_argv_cannot_escape_the_checkout(self):
        with self.assertRaisesRegex(KitError, "escapes"):
            C.candidate_argv("python", tmpdir(self), "../outside.py", [])


class TrustedDriverTree(unittest.TestCase):
    """Trusted-artifact verification: wheels admitted by the hash-locked requirements, installed bytes equal to
    the wheel members. Independent of the installed RECORD, which an attacker can rewrite with the file."""

    def build(self):
        import zipfile
        from pk_common import sha256
        d = tmpdir(self)
        wheels, site = d / "wheels", d / "site"
        wheels.mkdir()
        members = {"psycopg/__init__.py": b"VERSION = 'example'\n",
                   "psycopg-3.2.9.dist-info/METADATA": b"Name: psycopg\n",
                   "psycopg-3.2.9.dist-info/WHEEL": b"Wheel-Version: 1.0\n",
                   "psycopg-3.2.9.dist-info/RECORD": b""}
        whl = wheels / "psycopg-3.2.9-py3-none-any.whl"
        with zipfile.ZipFile(whl, "w") as z:
            for rel, data in members.items():
                z.writestr(rel, data)
        for rel, data in members.items():
            (site / rel).parent.mkdir(parents=True, exist_ok=True)
            (site / rel).write_bytes(data)
        (site / "psycopg-3.2.9.dist-info/INSTALLER").write_bytes(b"pip\n")
        rows = [f"{rel},{C._record_hash(data)},{len(data)}" for rel, data in
                [*members.items(), ("psycopg-3.2.9.dist-info/INSTALLER", b"pip\n")] if not rel.endswith("RECORD")]
        rows.append("psycopg-3.2.9.dist-info/RECORD,,")
        (site / "psycopg-3.2.9.dist-info/RECORD").write_text("\n".join(rows) + "\n", encoding="utf-8")
        req = "# hash-locked\npsycopg==3.2.9 \\\n    --hash=sha256:" + sha256(whl.read_bytes()) + "\n"
        return site, wheels, req

    def test_clean_tree_is_trusted(self):
        site, wheels, req = self.build()
        problems, dig = C.check_db_site_wheels(site, wheels, req)
        self.assertEqual(problems, [])
        self.assertEqual(len(dig), 64)

    def test_tamper_with_a_matching_record_is_caught(self):
        site, wheels, req = self.build()
        data = b"VERSION = 'tampered'\n"
        (site / "psycopg/__init__.py").write_bytes(data)
        rec = site / "psycopg-3.2.9.dist-info/RECORD"
        lines = rec.read_text(encoding="utf-8").splitlines()
        lines = [f"psycopg/__init__.py,{C._record_hash(data)},{len(data)}" if x.startswith("psycopg/") else x
                 for x in lines]
        rec.write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.assertEqual(C.check_db_site_files(site)[0], [])                     # RECORD alone is fooled
        self.assertIn("psycopg/__init__.py: differs from its admitted wheel",
                      C.check_db_site_wheels(site, wheels, req)[0])

    def test_unadmitted_wheel_bytecode_and_missing_wheel_refused(self):
        site, wheels, req = self.build()
        problems = C.check_db_site_wheels(site, wheels, req.replace("sha256:", "sha256:0")[:-2] + "\n")[0]
        self.assertTrue(any("not admitted" in p for p in problems), problems)
        (site / "psycopg" / "__pycache__").mkdir()
        (site / "psycopg" / "__pycache__" / "x.cpython-313.pyc").write_bytes(b"\x00")
        problems = C.check_db_site_wheels(site, wheels, req)[0]
        self.assertTrue(any("__pycache__" in p and "not from an admitted wheel" in p for p in problems), problems)
        problems = C.check_db_site_wheels(site, wheels, req + "six==1.17.0 --hash=sha256:" + "1" * 64 + "\n")[0]
        self.assertTrue(any("no admitted wheel for ['six==1.17.0']" in p for p in problems), problems)

    def test_requirements_must_be_hash_locked(self):
        with self.assertRaisesRegex(KitError, "hash-locked"):
            C.requirement_hashes("psycopg==3.2.9\n")


if __name__ == "__main__":
    unittest.main()
