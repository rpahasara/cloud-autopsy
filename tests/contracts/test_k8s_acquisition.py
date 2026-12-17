"""G13: the shared Kubernetes acquisition primitives (``contracts/k8s_acquisition.py``). Offline.

Also enforces the physical-copy rule: the adapter runs under isolation with only ``worker/adapters`` readable,
so ``worker/adapters/k8s_adapter/k8s_acquisition.py`` must be byte-identical to the contracts source, and the
module must import nothing (the same bytes then behave the same in both places).
"""

import ast
import hashlib
import unittest
from pathlib import Path

import _support  # noqa: F401  (adds src to the path)
from cloud_autopsy.contracts import k8s_acquisition as KA

SRC = Path(__file__).resolve().parents[2] / "src" / "cloud_autopsy"
SOURCE = SRC / "contracts" / "k8s_acquisition.py"
COPY = SRC / "worker" / "adapters" / "k8s_adapter" / "k8s_acquisition.py"


class PhysicalCopy(unittest.TestCase):
    def test_adapter_copy_is_byte_identical(self):
        source, copy = SOURCE.read_bytes(), COPY.read_bytes()
        self.assertEqual(hashlib.sha256(copy).hexdigest(), hashlib.sha256(source).hexdigest(),
                         "edit contracts/k8s_acquisition.py and copy it to worker/adapters/k8s_adapter/")

    def test_module_imports_nothing(self):
        tree = ast.parse(SOURCE.read_bytes())
        self.assertEqual([n.lineno for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))], [])

    def test_module_uses_no_io_or_clock_names(self):
        names = {n.id for n in ast.walk(ast.parse(SOURCE.read_bytes())) if isinstance(n, ast.Name)}
        self.assertFalse(names & {"open", "print", "input", "exec", "eval", "compile", "__import__", "globals"})

    def test_line_endings_are_lf(self):
        self.assertEqual(SOURCE.read_bytes().count(b"\r"), 0)


class Status(unittest.TestCase):
    def test_table(self):
        want = {200: KA.OK, 410: KA.EXPIRED, 401: KA.DENIED, 403: KA.DENIED, 429: KA.THROTTLED, 404: KA.NOT_FOUND,
                400: KA.BAD_REQUEST, 405: KA.BAD_REQUEST, 406: KA.BAD_REQUEST, 415: KA.BAD_REQUEST,
                422: KA.BAD_REQUEST}
        for code in range(100, 600):
            self.assertEqual(KA.classify_status(code), want.get(code, KA.UNAVAILABLE), code)
        self.assertEqual(KA.classify_status(None), KA.UNAVAILABLE)


class ListPage(unittest.TestCase):
    OK = {"apiVersion": "v1", "kind": "PodList", "metadata": {"resourceVersion": "1"}, "items": []}

    def check(self, page):
        return KA.check_list_page(page, "v1", "PodList")

    def test_well_shaped(self):
        code, meta, items = self.check(dict(self.OK))
        self.assertEqual((code, meta, items), (None, {"resourceVersion": "1"}, []))

    def test_codes_in_order(self):
        cases = [
            ([], KA.PAGE_NOT_OBJECT),
            ({"kind": "PodList", "metadata": {}, "items": []}, KA.PAGE_TYPE_MISSING),
            (dict(self.OK, kind=1), KA.PAGE_TYPE_MISSING),
            (dict(self.OK, apiVersion="v2"), KA.PAGE_TYPE_MISMATCH),
            (dict(self.OK, kind="ServiceList", items={}), KA.PAGE_TYPE_MISMATCH),  # type before items
            (dict(self.OK, metadata=[]), KA.PAGE_METADATA_INVALID),
            (dict(self.OK, metadata=[], items={}), KA.PAGE_METADATA_INVALID),     # metadata before items
            (dict(self.OK, items={}), KA.PAGE_ITEMS_INVALID),
            ({k: v for k, v in self.OK.items() if k != "items"}, KA.PAGE_ITEMS_INVALID),
        ]
        for page, code in cases:
            with self.subTest(page=page):
                self.assertEqual(self.check(page), (code, None, None))

    def test_resource_version_is_not_judged_here(self):
        self.assertIsNone(self.check(dict(self.OK, metadata={}))[0])


class Attempt(unittest.TestCase):
    def test_collection_resource_version_equality_only(self):
        a = KA.ListAttempt()
        self.assertTrue(a.same_collection("9"))
        self.assertTrue(a.same_collection("9"))
        self.assertFalse(a.same_collection("10"))   # no ordering: any difference is a change
        self.assertFalse(a.same_collection("8"))
        self.assertEqual(a.collection_rv, "9")

    def test_duplicate_uids(self):
        a = KA.ListAttempt()
        self.assertTrue(a.first_sighting("u1"))
        self.assertTrue(a.first_sighting("u2"))
        self.assertFalse(a.first_sighting("u1"))

    def test_a_new_attempt_carries_nothing_over(self):
        a = KA.ListAttempt()
        a.same_collection("9")
        a.first_sighting("u1")
        b = KA.ListAttempt()
        self.assertIsNone(b.collection_rv)
        self.assertTrue(b.first_sighting("u1"))
        self.assertTrue(b.same_collection("10"))

    def test_restart_bound(self):
        self.assertEqual([KA.may_restart(n, 2) for n in range(4)], [True, True, False, False])
        self.assertFalse(KA.may_restart(0, 0))


class ContinueToken(unittest.TestCase):
    def test_end_of_list(self):
        for meta in ({}, {"continue": None}, {"continue": ""}):
            self.assertEqual(KA.next_continue_token(meta), (None, None), meta)

    def test_valid_tokens(self):
        for token in ("t1", "a b", "~" * KA.MAX_TOKEN_CHARS, "eyJ2IjoibWV0YS5rOHMuaW8vdjEifQ=="):
            self.assertEqual(KA.next_continue_token({"continue": token}), (token, None))

    def test_invalid_tokens(self):
        for value in (0, 5, False, True, [], ["x"], {}, "a\nb", "a\x7fb", "é", "t" * (KA.MAX_TOKEN_CHARS + 1)):
            with self.subTest(value=value):
                self.assertEqual(KA.next_continue_token({"continue": value}), (None, KA.TOKEN_INVALID))


class WatchEvent(unittest.TestCase):
    def test_envelope(self):
        obj = {"metadata": {}}
        for kind in ("ADDED", "MODIFIED", "DELETED", "BOOKMARK"):
            self.assertEqual(KA.classify_watch_event({"type": kind, "object": obj}), (None, kind, obj))
        for doc in (None, [], "x", {}, {"type": "ADDED"}, {"type": "WHAT", "object": {}},
                    {"type": "ADDED", "object": []}, {"type": ["ADDED"], "object": {}}):
            with self.subTest(doc=doc):
                self.assertEqual(KA.classify_watch_event(doc), (KA.EVENT_INVALID, None, None))

    def test_error_events(self):
        for code, want in ((410, KA.EXPIRED), (401, KA.DENIED), (403, KA.DENIED), (500, KA.UNAVAILABLE),
                           (None, KA.UNAVAILABLE), ("410", KA.UNAVAILABLE), (404, KA.UNAVAILABLE)):
            obj = {} if code is None else {"code": code}
            self.assertEqual(KA.classify_watch_event({"type": "ERROR", "object": obj})[0], want, code)


class Printable(unittest.TestCase):
    def test_rule(self):
        self.assertTrue(KA.printable(" ~", 2))
        for text, n in (("", 5), ("abc", 2), ("a\tb", 5), ("a\x1fb", 5), ("a\x7fb", 5), (b"ab", 5), (None, 5)):
            self.assertFalse(KA.printable(text, n), (text, n))


if __name__ == "__main__":
    unittest.main()
