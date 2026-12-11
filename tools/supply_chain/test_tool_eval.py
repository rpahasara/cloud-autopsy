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


if __name__ == "__main__":
    unittest.main()
