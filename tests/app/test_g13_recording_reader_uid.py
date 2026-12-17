"""G13-F5: a malformed item UID in a recording response file (recordings 0.1 to 0.3, ``app/k8s_recording``).

Before (``72193a6`` and ``95828db``): ``_load_response`` tested UIDs with a set, so a list- or object-valued
UID raised ``TypeError`` out of ``_load_response`` and out of the public ``convert``; ``1`` and ``True`` collided
as ``item_duplicate``. Integer, boolean, null and missing UIDs were already refused later by the item
conversion (``uid_invalid``), failing the acquisition (``invalid_response``).

After: a present UID that is not a string is ``_ItemInvalid("uid_invalid")`` in ``_load_response``, the code
the conversion already used, so integer and boolean results are unchanged and no completeness is claimed.
Missing and null keep their legacy handling (one is ``uid_invalid`` at conversion; a second is
``item_duplicate``). Diagnostics carry the fixed code only. Recording 0.3 and the watch reader (0.4 to 0.8,
G13-F6, not corrected) are covered in ``tests/collector/test_g13_recording_reader_uid.py``. Synthetic only.
"""

import copy
import hashlib
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from cloud_autopsy.app import k8s_recording as R  # noqa: E402
from cloud_autopsy.contracts import canonical  # noqa: E402
from cloud_autopsy.contracts import evidence as ev  # noqa: E402

EXAMPLES = {"0.1": (ROOT / "examples/k8s-recordings/rollout-complete", ev.KIND_REGISTRY_VERSION),
            "0.2": (ROOT / "examples/k8s-recordings/snapshot-complete", ev.KIND_REGISTRY_VERSION_V2)}
MARK = "PLANTED-UID-VALUE-f51"
MALFORMED = {"list": [MARK], "object": {"v": MARK}, "integer": 7, "boolean": True, "false": False}


def load(uids):
    items = []
    for i, uid in enumerate(uids):
        meta = {"name": f"a{i}", "namespace": "team-a"}
        if uid != "MISSING":
            meta["uid"] = uid
        items.append({"kind": "Pod", "metadata": meta})
    body = {"apiVersion": "v1", "kind": "PodList", "metadata": {"resourceVersion": "1"}, "items": items}
    data = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "r.json").write_bytes(data)
        return R._load_response(Path(d), {"file": "r.json", "sha256": hashlib.sha256(data).hexdigest()}, "pods")


def altered(test, version, mutate):
    """A temporary copy of a checked-in example with its pods response altered and re-hashed."""
    src, kinds = EXAMPLES[version]
    d = Path(tempfile.mkdtemp()) / "rec"
    test.addCleanup(shutil.rmtree, d.parent)
    shutil.copytree(src, d)
    manifest = json.loads((d / "recording.json").read_text())
    response = next(r for r in manifest["responses"] if r["resource"] == "pods")
    body = json.loads((d / response["file"]).read_bytes())
    mutate(body["items"])
    data = canonical.canonical_bytes(body)
    (d / response["file"]).write_bytes(data)
    response["sha256"] = hashlib.sha256(data).hexdigest()
    (d / "recording.json").write_text(json.dumps(manifest))
    return R.convert(d, kinds)


def pods_entry(conversion):
    return next(a for a in conversion.report["acquisitions"] if a["query_id"] == "k8s.pods")


class LoadResponseTests(unittest.TestCase):
    def test_malformed_uids_are_typed_invalid_items(self):
        for name, uid in MALFORMED.items():
            with self.subTest(name):
                with self.assertRaises(R._ItemInvalid) as cm:
                    load([uid])  # before (list, object): TypeError
                self.assertEqual(cm.exception.code, "uid_invalid")

    def test_one_and_true_do_not_collide(self):
        with self.assertRaises(R._ItemInvalid) as cm:
            load([1, True])
        self.assertEqual(cm.exception.code, "uid_invalid")  # before: item_duplicate

    def test_missing_and_null_keep_legacy_handling(self):
        for uids in (["MISSING"], [None]):
            with self.subTest(uids=uids):
                self.assertEqual(len(load(uids)[0]), 1)  # loaded; refused at conversion (below)
        for uids in (["MISSING", "MISSING"], [None, None], ["MISSING", None]):
            with self.subTest(uids=uids):
                with self.assertRaises(R._ItemInvalid) as cm:
                    load(uids)
                self.assertEqual(cm.exception.code, "item_duplicate")

    def test_valid_and_valid_duplicate_uids_are_unchanged(self):
        self.assertEqual(len(load(["u1", "u2"])[0]), 2)
        with self.assertRaises(R._ItemInvalid) as cm:
            load(["u1", "u1"])
        self.assertEqual(cm.exception.code, "item_duplicate")


class PublicConversionTests(unittest.TestCase):
    def test_malformed_uids_fail_the_acquisition_without_a_crash(self):
        for version in EXAMPLES:
            for name, uid in list(MALFORMED.items()) + [("null", None), ("missing", "MISSING")]:
                with self.subTest(version=version, uid=name):
                    def mutate(items, uid=uid):
                        if uid == "MISSING":
                            items[0]["metadata"].pop("uid")
                        else:
                            items[0]["metadata"]["uid"] = uid
                    entry = pods_entry(altered(self, version, mutate))
                    self.assertEqual((entry["outcome"], entry["reason"], entry["item_errors"]),
                                     ("failed", "invalid_response", {"uid_invalid": 1}))
                    self.assertNotIn(MARK, json.dumps(entry))

    def test_one_and_true_fail_as_invalid_uids(self):
        def mutate(items):
            items.append(copy.deepcopy(items[0]))
            items[1]["metadata"]["name"] += "-b"
            items[0]["metadata"]["uid"], items[1]["metadata"]["uid"] = 1, True
        entry = pods_entry(altered(self, "0.1", mutate))
        self.assertEqual(entry["item_errors"], {"uid_invalid": 1})

    def test_unaltered_examples_convert_as_before(self):
        for version, (src, kinds) in EXAMPLES.items():
            with self.subTest(version=version):
                entry = pods_entry(altered(self, version, lambda items: None))
                self.assertEqual(entry["outcome"], pods_entry(R.convert(src, kinds))["outcome"])
                self.assertNotEqual(entry["outcome"], "failed")


if __name__ == "__main__":
    unittest.main()
