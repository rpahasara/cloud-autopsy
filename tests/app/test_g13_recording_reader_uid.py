"""G13-F5 (found while investigating G13-F3; recorded, **not corrected**): the app-layer recording reader.

``app/k8s_recording._load_response`` checks duplicate item UIDs of a recorded response with a set, so a list-
or object-valued UID in a recording response file raises ``TypeError`` instead of a typed ``_ItemInvalid``.
Collector-written recordings cannot contain one (the projection keeps only string UIDs), so this needs a
hand-made or altered recording file. The GO authorized the collector correction only; changing this reader is
an owner decision. This test pins the present behaviour so that a change is deliberate. Synthetic data only.
"""

import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from cloud_autopsy.app import k8s_recording as R


def load(uid):
    body = {"apiVersion": "v1", "kind": "PodList", "metadata": {"resourceVersion": "1"},
            "items": [{"kind": "Pod", "metadata": {"name": "a", "namespace": "team-a", "uid": uid}}]}
    data = json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "r.json").write_bytes(data)
        return R._load_response(Path(d), {"file": "r.json", "sha256": hashlib.sha256(data).hexdigest()}, "pods")


class RecordingReaderUidTests(unittest.TestCase):
    def test_unhashable_uids_raise_type_error(self):
        for uid in (["x"], {"k": "v"}):
            with self.subTest(uid=type(uid).__name__):
                with self.assertRaises(TypeError):
                    load(uid)

    def test_scalar_and_null_uids_load(self):
        for uid in (7, True, None, "u1"):
            with self.subTest(uid=uid):
                self.assertEqual(len(load(uid)[0]), 1)


if __name__ == "__main__":
    unittest.main()
