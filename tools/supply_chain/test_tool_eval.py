"""Offline tests of the CA-MS-04 tool-evaluation gate (tools/tool_eval/evaluate.py). No network, no tool runs.

The gate itself runs only in the scratch workflow; here its parsing and classification are checked against
synthetic inputs, and the committed records are checked for completeness.
"""

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "tool_eval"))

import evaluate as EVAL  # noqa: E402

PERMITTED = set(EVAL.records()["permitted_licences"])


def uvarint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        out.append(b | (0x80 if n else 0))
        if not n:
            return bytes(out)


def synthetic_binary(modinfo, version="go1.25.0"):
    sentinel = bytes.fromhex("3077af0c9274080241e1c107e6d618e6")  # Go's real sentinel bytes are not UTF-8
    mod = sentinel + modinfo.encode() + sentinel
    header = EVAL.MAGIC + bytes([8, 0x2]) + b"\0" * 16
    return b"\x7fELF-synthetic" + b"\0" * 50 + header + uvarint(len(version)) + version.encode() + \
        uvarint(len(mod)) + mod + b"\0" * 32


class BuildInfoTests(unittest.TestCase):
    def test_modules_and_replacements_are_read_without_executing(self):
        info = ("path\texample.com/tool\nmod\texample.com/tool\tv1.2.3\th1:x\n"
                "dep\texample.com/a\tv0.1.0\th1:a\ndep\texample.com/b\tv0.2.0\n=>\texample.com/b-fork\tv0.2.1\th1:b\n"
                "build\t-trimpath=true\n")
        go, main, deps = EVAL.go_buildinfo(synthetic_binary(info))
        self.assertEqual((go, main), ("go1.25.0", ("example.com/tool", "v1.2.3")))
        self.assertEqual(deps, [("example.com/a", "v0.1.0"), ("example.com/b-fork", "v0.2.1")])

    def test_a_copy_of_the_magic_string_elsewhere_is_skipped(self):
        # A tool that reads Go binaries (Syft, OSV-Scanner) holds the magic as a constant in its data.
        info = "mod\texample.com/tool\tv1.0.0\t\ndep\texample.com/a\tv0.1.0\t\n"
        decoy = b"\0" * 3 + EVAL.MAGIC + b"\xff" * 40 + b"\0" * 7  # unaligned, then 64 bytes in total
        aligned_decoy = EVAL.MAGIC + bytes([8, 2]) + b"\0" * 16 + b"\xff\xff" + b"\0" * 14
        _, main, deps = EVAL.go_buildinfo(decoy + aligned_decoy + synthetic_binary(info)[:])
        self.assertEqual(main, ("example.com/tool", "v1.0.0"))
        self.assertEqual(deps, [("example.com/a", "v0.1.0")])

    def test_a_build_from_a_file_argument_names_no_module_version(self):
        info = "path\tcommand-line-arguments\ndep\texample.com/a\tv0.1.0\t\n"
        _, main, deps = EVAL.go_buildinfo(synthetic_binary(info))
        self.assertEqual(main, ("command-line-arguments", None))
        self.assertEqual(deps, [("example.com/a", "v0.1.0")])

    def test_a_file_without_build_information_is_refused(self):
        with self.assertRaises(ValueError):
            EVAL.go_buildinfo(b"\x7fELF not a go binary")


class LicenceGateTests(unittest.TestCase):
    def test_classification(self):
        known = {"a@1": ["MIT"], "b@1": ["Apache-2.0 AND BSD-3-Clause"], "c@1": ["MPL-2.0"],
                 "d@1": ["Apache-2.0 OR GPL-2.0"], "e@1": ["non-standard"], "f@1": [], "g@1": ["Apache-2.0 AND CC-BY-SA-4.0"]}
        verdicts = EVAL.classify(sorted(known) + ["h@1"], known, PERMITTED)
        self.assertEqual(verdicts["a@1"], "permitted")
        self.assertEqual(verdicts["b@1"], "permitted")
        self.assertEqual(verdicts["c@1"], "not_permitted:MPL-2.0")  # weak copyleft is not permitted
        self.assertEqual(verdicts["d@1"], "permitted")  # a permitted alternative
        self.assertEqual(verdicts["e@1"], "not_permitted:non-standard")
        self.assertEqual(verdicts["f@1"], "unknown")
        self.assertTrue(verdicts["g@1"].startswith("not_permitted"))
        self.assertEqual(verdicts["h@1"], "unknown")  # not in the snapshot
        self.assertEqual(EVAL._summary(verdicts)["decision"], "refused:licence")
        self.assertEqual(EVAL._summary({"a@1": "permitted"})["decision"], "execution_permitted")

    def test_records_name_exact_versions_hashes_licences_endpoints_and_privileges(self):
        recs = EVAL.records()
        self.assertEqual(set(recs["tools"]), {"nsjail", "pip-audit", "osv-scanner", "gitleaks", "syft", "cosign"})
        for name, tool in recs["tools"].items():
            with self.subTest(tool=name):
                for key in ("version", "repository", "tag", "commit", "licence", "licence_source", "privileges",
                            "endpoints"):
                    self.assertTrue(tool.get(key), key)
                self.assertRegex(tool["commit"], r"^[0-9a-f]{40}$")
                if "artifact" in tool:
                    self.assertRegex(tool["artifact"]["sha256"], r"^[0-9a-f]{64}$")
        snapshot = EVAL.snapshot()
        for name in ("pip-audit", "osv-scanner", "gitleaks", "syft", "cosign"):
            self.assertTrue(snapshot.get(name), name)


class EvaluationExceptionTests(unittest.TestCase):
    """B-12: identified MPL, LGPL, GPL and CC licences are allowed only for E-1 evaluation; unknown never."""

    def setUp(self):
        self.permitted, self.exception = EVAL.policy()

    def verdicts(self, known, scope=EVAL.EVALUATION_SCOPE):
        v = EVAL.classify(sorted(known), known, self.permitted, exception=self.exception)
        return v, EVAL._summary(v, scope)

    def test_identified_weak_copyleft_is_evaluation_only(self):
        v, s = self.verdicts({"a@1": ["MIT"], "b@1": ["MPL-2.0"], "c@1": ["Apache-2.0 AND CC-BY-SA-4.0"]})
        self.assertEqual(v["b@1"], "exception:MPL-2.0")
        self.assertEqual(s["decision"], "evaluation_permitted_under_exception")
        self.assertEqual(set(s["under_exception"]), {"b@1", "c@1"})
        _, other = self.verdicts({"b@1": ["MPL-2.0"]}, scope="product-runtime")
        self.assertEqual(other["decision"], "refused:scope")  # unauthorized execution scope

    def test_unknown_and_unlisted_licences_are_refused_in_every_scope(self):
        for known in ({"a@1": []}, {"a@1": ["non-standard"]}, {"a@1": ["AGPL-3.0-only"]},
                      {"a@1": ["MPL-2.0"], "b@1": []}):
            with self.subTest(known=known):
                _, s = self.verdicts(known)
                self.assertEqual(s["decision"], "refused:licence")

    def test_only_permitted_licences_need_no_exception(self):
        _, s = self.verdicts({"a@1": ["MIT"], "b@1": ["Apache-2.0 OR GPL-2.0-or-later"]})
        self.assertEqual(s["decision"], "execution_permitted")

    def test_expressions(self):
        allowed = {"MIT", "Apache-2.0"}
        self.assertTrue(EVAL._expr_ok("(Apache-2.0 OR GPL-2.0-or-later) AND MIT", allowed))
        self.assertFalse(EVAL._expr_ok("(Apache-2.0 OR MIT) AND CC-BY-4.0", allowed))
        self.assertTrue(EVAL._expr_ok("GPL-2.0 OR (MIT AND Apache-2.0)", allowed))


class ResolutionTests(unittest.TestCase):
    def test_versions_and_names_are_normalised_only_where_equivalent(self):
        known = {"boolean-py@5.0.0": ["BSD-2-Clause"], "pip@26.3.0": ["MIT"]}
        self.assertEqual(EVAL.lookup("boolean.py@5.0", "pypi", known, {})[0], ["BSD-2-Clause"])
        self.assertEqual(EVAL.lookup("pip@26.3.1", "pypi", known, {}), ([], None))  # drift is not equivalence
        self.assertEqual(EVAL.lookup("example.com/m@v1.0", "go", {"example.com/m@v1.0.0": ["MIT"]}, {}), ([], None))

    def test_every_locked_package_has_an_exact_version_resolution(self):
        resolved = EVAL.resolutions()
        lock = EVAL.read_lock(EVAL.HERE / "pip-audit.lock")
        self.assertEqual(len(lock), 28)
        self.assertEqual(lock["pip-audit@2.10.1"], EVAL.records()["tools"]["pip-audit"]["artifact"]["sha256"])
        for component in lock:
            with self.subTest(component=component):
                entry = resolved[f"pypi:{component}"]
                self.assertTrue(entry["evidence"])
                self.assertNotEqual(entry["status"], "unresolved_policy_class")

    def test_the_public_domain_dedication_is_approved_only_as_the_exact_component_for_syft(self):
        resolved = EVAL.resolutions()
        key = "github.com/xi2/xz@v0.0.0-20171230120015-48954b6210f8"
        expr = "LicenseRef-public-domain-dedication"
        self.assertEqual(resolved["go:" + key]["status"], "identified_public_domain_dedication")
        self.assertEqual(EVAL.lookup(key, "go", {}, resolved)[0], [expr])
        permitted, exception = EVAL.policy()
        self.assertNotIn(expr, permitted | exception)  # not a licence family of the B-12 exception
        approval = EVAL.records()["evaluation_exception"]["exact_components"][0]
        self.assertEqual(approval["licence_git_blob"], "b56f2e6a2ca4e686c1a1a32d401fea5ff0ea6ab3")
        self.assertEqual(approval["tools"], ["syft"])

        def decide(component, tool="syft", scope=EVAL.EVALUATION_SCOPE, known=None):
            v = EVAL.classify([component], known or {}, permitted, exception=exception, resolved=resolved,
                              exact=EVAL.exact_approvals(tool, "go"))
            return v[component], EVAL._summary(v, scope)["decision"]

        self.assertEqual(decide(key), ("exception:" + expr, "evaluation_permitted_under_exception"))
        # refused for another tool, another scope, another version or another (even similar) classification
        self.assertEqual(decide(key, tool="gitleaks")[1], "refused:licence")
        self.assertEqual(decide(key, scope="product-runtime")[1], "refused:scope")
        other = "github.com/xi2/xz@v0.0.0-20171230120015-000000000000"
        self.assertEqual(decide(other, known={other: [expr]})[1], "refused:licence")
        self.assertEqual(decide("example.com/pd@v1.0.0", known={"example.com/pd@v1.0.0": [expr]})[1],
                         "refused:licence")
        self.assertEqual(EVAL.classify([key], {}, permitted, exception=exception,
                                       overrides={key: ["LicenseRef-public-domain"]},
                                       exact=EVAL.exact_approvals("syft", "go"))[key],
                         "not_permitted:LicenseRef-public-domain")
        # without the exception (no e1 licences passed) an exact approval grants nothing
        self.assertEqual(EVAL.classify([key], {}, permitted, resolved=resolved,
                                       exact=EVAL.exact_approvals("syft", "go"))[key], "not_permitted:" + expr)

    def test_every_resolution_cites_exact_version_evidence(self):
        for key, entry in EVAL.resolutions().items():
            with self.subTest(key=key):
                self.assertIn(entry["version"], key)
                for item in entry["evidence"]:
                    self.assertTrue(item["source"].startswith("https://"))


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.tool = EVAL.records()["tools"]["gitleaks"]
        self.member = self.tool["artifact"]["member_sha256"]
        self.good = {"name": "gitleaks", "tool": self.tool["repository"], "source_commit": self.tool["commit"],
                     "toolchain_sha256": self.tool["identity"]["toolchain"]["sha256"], "built_sha256": self.member}

    def test_a_matching_reproducible_build_establishes_identity(self):
        self.assertTrue(EVAL.identity_from_evidence(self.tool, self.member, self.good)[0])

    def test_identity_is_refused_without_matching_evidence(self):
        self.assertFalse(EVAL.identity_from_evidence(self.tool, self.member, None)[0])
        for field, value in (("built_sha256", "0" * 64), ("source_commit", "1" * 40), ("toolchain_sha256", "2" * 64)):
            with self.subTest(field=field):
                self.assertFalse(EVAL.identity_from_evidence(self.tool, self.member, dict(self.good, **{field: value}))[0])
        # a release binary whose bytes differ from the pinned member is refused even with "matching" evidence
        self.assertFalse(EVAL.identity_from_evidence(self.tool, "3" * 64, dict(self.good, built_sha256="3" * 64))[0])

    def test_lock_entries_need_one_exact_hash(self):
        import tempfile, os
        with tempfile.NamedTemporaryFile("w", suffix=".lock", delete=False, encoding="utf-8") as fh:
            fh.write("a==1.0 \\\n    --hash=sha256:" + "a" * 64 + "\nb>=2\nc==3\n")
        self.addCleanup(os.unlink, fh.name)
        self.assertEqual(EVAL.read_lock(fh.name), {"a@1.0": "a" * 64})


if __name__ == "__main__":
    unittest.main()
