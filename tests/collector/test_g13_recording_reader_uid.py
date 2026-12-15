"""Malformed item UIDs in recordings written by the collector. Synthetic only.

G13-F5 (corrected), recording 0.3: a collector list-mode recording whose pods response is altered to hold a
malformed UID fails the acquisition with ``uid_invalid`` through the public ``convert`` (before: list or object
raised ``TypeError``).

G13-F6 (found while assessing F5; recorded, **not corrected**): the watch-recording reader
(``app/k8s_watch_recording``, recordings 0.4 to 0.8) keys ``state.seen`` and ``state.revisions`` by UID, and its
object check does not check the UID's type, so a list- or object-valued UID in a list item or an event object
raises ``TypeError`` out of ``convert``. Integer, boolean, null and missing UIDs are already counted as
``uid_invalid``. The corrections GO authorized ``_load_response`` only; this test pins the present behaviour
so that a change is deliberate. The collector cannot write either form (G13-F3); it needs an altered file.
"""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import _fake_api as F
import test_watch_recording as TW
from cloud_autopsy.app import k8s_recording as K
from cloud_autopsy.collector import collect as co
from cloud_autopsy.contracts import canonical
from cloud_autopsy.contracts import evidence as ev


def pods_entry(conversion):
    return next(a for a in conversion.report["acquisitions"] if a["query_id"] == "k8s.pods")


class Recording03(unittest.TestCase):
    def collected(self):
        out = F.tempdir(self) / "run"
        clock = F.Clock()
        co.run(co.CollectorConfig(server="https://127.0.0.1:6443", ca_file=Path("unused"), token_file=Path("unused"),
                                  namespace="ca-demo", cluster_id="ca-kind-synthetic", recording_id="ca-g13-f5",
                                  page_limit=2), out, transport=F.FakeApi(), wall_ms=clock.wall_ms,
               monotonic=clock.monotonic)
        return out / "recording"

    def alter(self, rec, uid):
        manifest = json.loads((rec / "recording.json").read_text())
        response = next(r for r in manifest["responses"] if r["resource"] == "pods")
        body = json.loads((rec / response["file"]).read_bytes())
        body["items"][0]["metadata"]["uid"] = uid
        data = canonical.canonical_bytes(body)
        (rec / response["file"]).write_bytes(data)
        response["sha256"] = hashlib.sha256(data).hexdigest()
        (rec / "recording.json").write_text(json.dumps(manifest))

    def test_malformed_uids_fail_the_acquisition_without_a_crash(self):
        for uid in (["x"], {"k": "v"}, 7, True, None):
            with self.subTest(uid=uid):
                rec = self.collected()
                self.alter(rec, uid)
                entry = pods_entry(K.convert(rec, ev.KIND_REGISTRY_VERSION_V2))
                self.assertEqual((entry["outcome"], entry["reason"], entry["item_errors"]),
                                 ("failed", "invalid_response", {"uid_invalid": 1}))

    def test_unaltered_recording_converts(self):
        self.assertNotEqual(pods_entry(K.convert(self.collected(), ev.KIND_REGISTRY_VERSION_V2))["outcome"], "failed")


class WatchRecordingF6(unittest.TestCase):
    def convert(self, where, uid):
        entries = TW.healthy()
        target = entries[0]["items"][0] if where == "list" else entries[2]["object"]
        target["metadata"]["uid"] = uid
        root = TW.write(Path(tempfile.mkdtemp()) / "rec", entries)
        return K.convert(root, ev.KIND_REGISTRY_VERSION_V3)

    def test_unhashable_uids_raise_type_error_pinned(self):
        for where in ("list", "event"):
            for uid in (["x"], {"k": "v"}):
                with self.subTest(where=where, uid=type(uid).__name__):
                    with self.assertRaises(TypeError):
                        self.convert(where, uid)

    def test_scalar_and_null_uids_are_counted_unconverted(self):
        for where in ("list", "event"):
            for uid in (7, True, None):
                with self.subTest(where=where, uid=uid):
                    self.assertEqual(pods_entry(self.convert(where, uid))["unconverted"], {"uid_invalid": 1})


if __name__ == "__main__":
    unittest.main()
